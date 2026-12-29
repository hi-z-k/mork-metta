#!/usr/bin/env python3
"""WAM Profile Capture Harness (Ticket 15).

Captures reproducible, paired plain vs. instrumented WAM benchmark runs with:
- Single child invocation per sample (stdout and stderr written directly to distinct files)
- Monotonic wall clock and Linux ``os.wait4`` resource usage (user, sys, CPU, peak RSS)
- GNU ``timeout`` enforcement with bounded kill grace (preserving exit codes and partial output)
- Exclusive output directory creation before any child starts
- Manifest validation with unique safe fixture IDs and manifest-relative path resolution
- One warmup per role per fixture, followed by alternating role order across measured pairs
- Explicit per-role build provenance from JSON (never inferred from the main checkout)
- Byte-for-byte stdout comparison for completed pairs and explicit incomplete markers on failure/timeout

Usage examples:
    # 1. Run paired capture against a manifest and explicit role provenance JSON:
    python3 diagnostics/full-profile/run.py \\
        --plain /path/to/plain/mork-metta \\
        --instrumented /path/to/inst/mork-metta \\
        --manifest diagnostics/full-profile/manifest.json \\
        --provenance diagnostics/full-profile/provenance.json \\
        --output-dir /tmp/profile-run-1

    # 2. Run self-contained smoke verification with synthetic children:
    python3 diagnostics/full-profile/run.py --smoke
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import os
import platform
import re
import shutil
import stat
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from typing import Any


SAFE_ID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,127}$")
DEFAULT_KILL_AFTER_S = 2.0


def sha256_file(path: Path) -> str:
    """Compute SHA-256 hex digest of a file."""
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def sha256_bytes(data: bytes) -> str:
    """Compute SHA-256 hex digest of bytes."""
    return hashlib.sha256(data).hexdigest()


def waitstatus_to_exitcode(status: int) -> int:
    """Convert raw wait status to a Python subprocess-style exit code."""
    if hasattr(os, "waitstatus_to_exitcode"):
        return os.waitstatus_to_exitcode(status)
    if os.WIFEXITED(status):
        return os.WEXITSTATUS(status)
    if os.WIFSIGNALED(status):
        return -os.WTERMSIG(status)
    return status


def format_cap(cap_s: int | float) -> str:
    """Format a timeout duration cleanly for GNU timeout."""
    if isinstance(cap_s, int) or float(cap_s).is_integer():
        return str(int(cap_s))
    return f"{float(cap_s):g}"


def detect_cpu_info() -> dict[str, Any]:
    """Read host CPU metadata without conflating backend names with CPU."""
    cpu_model: str | None = None
    cpuinfo_path = Path("/proc/cpuinfo")
    if cpuinfo_path.is_file():
        try:
            for line in cpuinfo_path.read_text(errors="replace").splitlines():
                if line.startswith(("model name", "Hardware", "Processor")):
                    _, _, value = line.partition(":")
                    candidate = value.strip()
                    if candidate:
                        cpu_model = candidate
                        break
        except OSError:
            cpu_model = None

    if not cpu_model:
        proc = platform.processor().strip()
        if proc:
            cpu_model = proc

    missing: list[str] = []
    if not cpu_model:
        missing.append("cpu_model")

    return {
        "cpu_model": cpu_model,
        "machine": platform.machine() or None,
        "cpu_count": os.cpu_count(),
        "platform": platform.platform(),
        "missing_fields": missing,
    }


def resolve_image_id(explicit_image_id: str | None = None) -> str | None:
    """Resolve an explicit container/image identifier (never a binary hash)."""
    if explicit_image_id is not None and explicit_image_id.strip():
        return explicit_image_id.strip()
    env_id = os.environ.get("MORK_IMAGE_ID", "").strip()
    if env_id:
        return env_id
    return None


def validate_executable(path: Path, label: str) -> Path:
    """Resolve and verify that a binary exists, is a regular file, and is executable."""
    resolved = path.resolve()
    if not resolved.exists():
        raise ValueError(f"{label} binary not found: {resolved}")
    if not resolved.is_file():
        raise ValueError(f"{label} binary is not a regular file: {resolved}")
    if not os.access(resolved, os.X_OK):
        raise ValueError(f"{label} binary is not executable: {resolved}")
    return resolved


def validate_safe_id(fid: Any) -> str:
    """Validate that a fixture ID is a unique, path-safe identifier."""
    if not isinstance(fid, str) or not fid:
        raise ValueError(f"Fixture id must be a non-empty string, got: {fid!r}")
    if ".." in fid or "/" in fid or "\\" in fid or not SAFE_ID_RE.match(fid):
        raise ValueError(
            f"Unsafe fixture id {fid!r}: must match {SAFE_ID_RE.pattern} without '..'"
        )
    return fid


def load_and_validate_manifest(manifest_path: Path) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    """Load and validate the manifest JSON and resolve fixture paths relative to it."""
    if not manifest_path.is_file():
        raise ValueError(f"Manifest file not found: {manifest_path}")
    try:
        manifest_data = json.loads(manifest_path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise ValueError(f"Invalid JSON in manifest {manifest_path}: {exc}") from exc

    if not isinstance(manifest_data, dict):
        raise ValueError(f"Manifest root must be a JSON object: {manifest_path}")

    fixtures_raw = manifest_data.get("fixtures")
    if not isinstance(fixtures_raw, list) or not fixtures_raw:
        raise ValueError("Manifest must contain a non-empty 'fixtures' array")

    manifest_dir = manifest_path.parent
    default_cwd_raw = manifest_data.get("cwd")
    if default_cwd_raw is not None:
        if not isinstance(default_cwd_raw, str) or not default_cwd_raw:
            raise ValueError("Manifest 'cwd' must be a non-empty string when provided")
        default_cwd = (
            Path(default_cwd_raw)
            if Path(default_cwd_raw).is_absolute()
            else manifest_dir / default_cwd_raw
        ).resolve()
        if not default_cwd.is_dir():
            raise ValueError(f"Manifest cwd directory not found: {default_cwd}")
    else:
        default_cwd = manifest_dir

    seen_ids: set[str] = set()
    resolved_fixtures: list[dict[str, Any]] = []
    for idx, entry in enumerate(fixtures_raw):
        if not isinstance(entry, dict):
            raise ValueError(f"Fixture at index {idx} must be a JSON object")

        fid = validate_safe_id(entry.get("id"))
        if fid in seen_ids:
            raise ValueError(f"Duplicate fixture id in manifest: {fid!r}")
        seen_ids.add(fid)

        raw_path = entry.get("path")
        if not isinstance(raw_path, str) or not raw_path:
            raise ValueError(f"Fixture {fid!r} must have a non-empty string 'path'")
        fpath = Path(raw_path)
        if not fpath.is_absolute():
            fpath = manifest_dir / fpath
        fpath = fpath.resolve()
        if not fpath.is_file():
            raise ValueError(f"Fixture file not found for {fid!r}: {fpath}")

        cap_s = entry.get("cap_s")
        if isinstance(cap_s, bool) or not isinstance(cap_s, (int, float)) or cap_s <= 0:
            raise ValueError(f"Fixture {fid!r} must have positive numeric 'cap_s', got: {cap_s!r}")

        pairs = entry.get("pairs", 3)
        if isinstance(pairs, bool) or not isinstance(pairs, int) or pairs < 1:
            raise ValueError(f"Fixture {fid!r} 'pairs' must be an integer >= 1, got: {pairs!r}")

        if "cwd" in entry and entry["cwd"] is not None:
            raw_cwd = entry["cwd"]
            if not isinstance(raw_cwd, str) or not raw_cwd:
                raise ValueError(f"Fixture {fid!r} 'cwd' must be a non-empty string")
            fcwd = Path(raw_cwd) if Path(raw_cwd).is_absolute() else manifest_dir / raw_cwd
            fcwd = fcwd.resolve()
            if not fcwd.is_dir():
                raise ValueError(f"Fixture {fid!r} cwd directory not found: {fcwd}")
        else:
            fcwd = default_cwd

        extra_args = entry.get("extra_args", [])
        if not isinstance(extra_args, list) or not all(isinstance(a, str) for a in extra_args):
            raise ValueError(f"Fixture {fid!r} 'extra_args' must be a list of strings")

        resolved_fixtures.append(
            {
                "id": fid,
                "path": fpath,
                "sha256": sha256_file(fpath),
                "cap_s": cap_s,
                "pairs": pairs,
                "cwd": fcwd,
                "extra_args": list(extra_args),
            }
        )

    return manifest_data, resolved_fixtures


def _normalize_role_provenance(
    role: str,
    raw: dict[str, Any] | None,
    actual_binary: Path,
    actual_binary_sha256: str,
    cli_image_id: str | None,
) -> dict[str, Any]:
    """Normalize explicit build provenance for one role without inferring from git."""
    src = raw if isinstance(raw, dict) else {}

    verified_hash = src.get("binary_sha256_verified") or src.get("binary_sha256")
    if verified_hash is not None and verified_hash != actual_binary_sha256:
        raise ValueError(
            f"Provenance binary hash mismatch for {role}: expected {verified_hash}, "
            f"actual {actual_binary_sha256} ({actual_binary})"
        )

    app_rev = src.get("app_rev")
    core_rev = src.get("core_rev")
    scryer_rev = src.get("scryer_rev")
    toolchain = src.get("toolchain")

    if "build_flags" in src:
        build_flags = src["build_flags"]
    elif any(k in src for k in ("cargo_flags", "rustflags", "rustc_bootstrap")):
        build_flags = {
            k: src[k]
            for k in ("cargo_flags", "rustflags", "rustc_bootstrap")
            if k in src
        }
    else:
        build_flags = None

    has_diff_key = any(
        k in src
        for k in (
            "source_diff",
            "diff_artifact_hash",
            "patch",
            "patch_sha256",
            "app_patch",
            "app_patch_sha256",
            "core_patch",
            "core_patch_sha256",
        )
    )
    source_diff = src.get("source_diff")
    if source_diff is None and "patch" in src:
        source_diff = src["patch"]

    diff_artifact_hash = src.get("diff_artifact_hash") or src.get("patch_sha256")
    patch_artifacts = {
        k: src[k]
        for k in ("app_patch", "app_patch_sha256", "core_patch", "core_patch_sha256")
        if k in src
    }

    image_id = src.get("image_id") or src.get("image") or resolve_image_id(cli_image_id)

    missing_fields: list[str] = []
    if not isinstance(app_rev, str) or not app_rev:
        missing_fields.append("app_rev")
    if not isinstance(core_rev, str) or not core_rev:
        missing_fields.append("core_rev")
    if not isinstance(toolchain, str) or not toolchain:
        missing_fields.append("toolchain")
    if build_flags is None or build_flags == "" or build_flags == [] or build_flags == {}:
        missing_fields.append("build_flags")
    if not has_diff_key:
        missing_fields.append("source_diff_or_hash")
    if not isinstance(image_id, str) or not image_id:
        missing_fields.append("image_id")

    result: dict[str, Any] = {
        "binary_path": str(actual_binary),
        "binary_sha256": actual_binary_sha256,
        "image_id": image_id,
        "app_rev": app_rev,
        "core_rev": core_rev,
        "scryer_rev": scryer_rev,
        "toolchain": toolchain,
        "build_flags": build_flags,
        "source_diff": source_diff,
        "diff_artifact_hash": diff_artifact_hash,
        "missing_fields": missing_fields,
    }
    if patch_artifacts:
        result["patch_artifacts"] = patch_artifacts
    return result


def load_provenance(
    provenance_path: Path | None,
    manifest_data: dict[str, Any],
    plain_bin: Path,
    inst_bin: Path,
    plain_sha256: str,
    inst_sha256: str,
    cli_image_id: str | None,
) -> dict[str, Any]:
    """Load explicit JSON provenance for both roles (never inferred from checkout)."""
    prov_source: str | None = None
    raw_prov: dict[str, Any] = {}

    if provenance_path is not None:
        resolved_prov = provenance_path.resolve()
        if not resolved_prov.is_file():
            raise ValueError(f"Provenance JSON file not found: {resolved_prov}")
        try:
            loaded = json.loads(resolved_prov.read_text(encoding="utf-8"))
        except json.JSONDecodeError as exc:
            raise ValueError(f"Invalid JSON in provenance file {resolved_prov}: {exc}") from exc
        if not isinstance(loaded, dict):
            raise ValueError(f"Provenance JSON root must be an object: {resolved_prov}")
        raw_prov = loaded.get("roles", loaded) if isinstance(loaded.get("roles"), dict) else loaded
        prov_source = str(resolved_prov)
    elif isinstance(manifest_data.get("provenance"), dict):
        mp = manifest_data["provenance"]
        raw_prov = mp.get("roles", mp) if isinstance(mp.get("roles"), dict) else mp
        prov_source = "manifest:provenance"
    elif isinstance(manifest_data.get("roles"), dict):
        raw_prov = manifest_data["roles"]
        prov_source = "manifest:roles"

    plain_raw = raw_prov.get("plain") if isinstance(raw_prov.get("plain"), dict) else None
    inst_raw = (
        raw_prov.get("instrumented")
        if isinstance(raw_prov.get("instrumented"), dict)
        else None
    )

    return {
        "source": prov_source,
        "roles": {
            "plain": _normalize_role_provenance(
                "plain", plain_raw, plain_bin, plain_sha256, cli_image_id
            ),
            "instrumented": _normalize_role_provenance(
                "instrumented", inst_raw, inst_bin, inst_sha256, cli_image_id
            ),
        },
    }


def run_sample(
    *,
    timeout_bin: str,
    exe: Path,
    exe_sha256: str,
    role: str,
    fixture: dict[str, Any],
    phase: str,
    pair: int,
    order_index: int,
    kill_after_s: float,
    sample_dir: Path,
    tag: str,
    host_info: dict[str, Any],
    image_id: str | None,
) -> dict[str, Any]:
    """Execute one child process sample under GNU timeout and capture wait4 metrics."""
    stdout_path = sample_dir / f"{tag}.stdout"
    stderr_path = sample_dir / f"{tag}.stderr"
    metrics_path = sample_dir / f"{tag}.metrics.json"

    child_argv = [str(exe), "--wam", str(fixture["path"]), *fixture["extra_args"]]
    # GNU timeout without --preserve-status preserves the child's normal exit code
    # and returns 124 on timeout while still applying --kill-after bounded grace.
    cmd_argv = [
        timeout_bin,
        f"--kill-after={format_cap(kill_after_s)}",
        format_cap(fixture["cap_s"]),
        *child_argv,
    ]

    missing_metrics: list[str] = []
    usage = None
    t0 = time.monotonic()
    with stdout_path.open("wb") as so, stderr_path.open("wb") as se:
        with subprocess.Popen(
            cmd_argv,
            cwd=str(fixture["cwd"]),
            stdout=so,
            stderr=se,
        ) as proc:
            try:
                _, status, usage = os.wait4(proc.pid, 0)
                exit_code = waitstatus_to_exitcode(status)
                proc.returncode = exit_code
            except (AttributeError, OSError):
                exit_code = proc.wait()
                usage = None
    wall_s = round(time.monotonic() - t0, 6)

    if usage is not None:
        user_s: float | None = round(float(usage.ru_utime), 6)
        sys_s: float | None = round(float(usage.ru_stime), 6)
        cpu_s: float | None = round(float(usage.ru_utime + usage.ru_stime), 6)
        raw_rss = int(usage.ru_maxrss)
        if raw_rss > 0:
            peak_rss_kib: int | None = raw_rss
        else:
            peak_rss_kib = None
            missing_metrics.append("peak_rss_kib")
    else:
        user_s = None
        sys_s = None
        cpu_s = None
        peak_rss_kib = None
        missing_metrics.extend(["user_s", "sys_s", "cpu_s", "peak_rss_kib"])

    if not host_info.get("cpu_model"):
        missing_metrics.append("cpu_model")
    if not image_id:
        missing_metrics.append("image_id")

    timed_out = exit_code == 124
    incomplete = exit_code != 0

    stdout_bytes = stdout_path.read_bytes()
    stderr_bytes = stderr_path.read_bytes()

    record: dict[str, Any] = {
        "fixture_id": fixture["id"],
        "phase": phase,
        "pair": pair,
        "order_index": order_index,
        "role": role,
        "cap_s": fixture["cap_s"],
        "kill_after_s": kill_after_s,
        "argv": cmd_argv,
        "child_argv": child_argv,
        "cwd": str(fixture["cwd"]),
        "binary_path": str(exe),
        "binary_sha256": exe_sha256,
        "input_path": str(fixture["path"]),
        "input_sha256": fixture["sha256"],
        "cpu_model": host_info.get("cpu_model"),
        "machine": host_info.get("machine"),
        "image_id": image_id,
        "exit_code": exit_code,
        "timed_out": timed_out,
        "incomplete": incomplete,
        "wall_s": wall_s,
        "wall_time_ms": round(wall_s * 1000.0, 3),
        "user_s": user_s,
        "sys_s": sys_s,
        "cpu_s": cpu_s,
        "peak_rss_kib": peak_rss_kib,
        "missing_metrics": missing_metrics,
        "stdout_path": str(stdout_path),
        "stderr_path": str(stderr_path),
        "stdout_bytes": len(stdout_bytes),
        "stdout_sha256": sha256_bytes(stdout_bytes),
        "stderr_bytes": len(stderr_bytes),
        "stderr_sha256": sha256_bytes(stderr_bytes),
    }
    metrics_path.write_text(json.dumps(record, indent=2) + "\n", encoding="utf-8")
    return record


def first_byte_mismatch(a: bytes, b: bytes) -> int | None:
    """Return the first byte offset where two byte strings differ, or None if equal."""
    if a == b:
        return None
    limit = min(len(a), len(b))
    for i in range(limit):
        if a[i] != b[i]:
            return i
    return limit


def compare_pair(
    fixture_id: str,
    pair: int,
    order: list[str],
    plain_rec: dict[str, Any],
    inst_rec: dict[str, Any],
    comparison_path: Path,
) -> dict[str, Any]:
    """Compare a measured plain/instrumented pair and save comparison metadata."""
    both_completed = (not plain_rec["incomplete"]) and (not inst_rec["incomplete"])

    if both_completed:
        plain_bytes = Path(plain_rec["stdout_path"]).read_bytes()
        inst_bytes = Path(inst_rec["stdout_path"]).read_bytes()
        mismatch_offset = first_byte_mismatch(plain_bytes, inst_bytes)
        stdout_equal: bool | None = mismatch_offset is None
        status = "completed"
        reason = None
        wall_delta_s = round(inst_rec["wall_s"] - plain_rec["wall_s"], 6)
        wall_ratio = (
            round(inst_rec["wall_s"] / plain_rec["wall_s"], 6)
            if plain_rec["wall_s"] > 0
            else None
        )
        cpu_delta_s = (
            round(inst_rec["cpu_s"] - plain_rec["cpu_s"], 6)
            if inst_rec["cpu_s"] is not None and plain_rec["cpu_s"] is not None
            else None
        )
        rss_delta_kib = (
            inst_rec["peak_rss_kib"] - plain_rec["peak_rss_kib"]
            if inst_rec["peak_rss_kib"] is not None and plain_rec["peak_rss_kib"] is not None
            else None
        )
    else:
        mismatch_offset = None
        stdout_equal = None
        status = "incomplete"
        reasons = []
        for label, rec in (("plain", plain_rec), ("instrumented", inst_rec)):
            if rec["timed_out"]:
                reasons.append(f"{label} timed out (exit {rec['exit_code']})")
            elif rec["incomplete"]:
                reasons.append(f"{label} failed (exit {rec['exit_code']})")
        reason = "; ".join(reasons)
        wall_delta_s = None
        wall_ratio = None
        cpu_delta_s = None
        rss_delta_kib = None

    comparison: dict[str, Any] = {
        "fixture_id": fixture_id,
        "pair": pair,
        "order": order,
        "status": status,
        "incomplete": not both_completed,
        "reason": reason,
        "both_completed": both_completed,
        "stdout_equal": stdout_equal,
        "first_mismatch_offset": mismatch_offset,
        "plain_exit_code": plain_rec["exit_code"],
        "instrumented_exit_code": inst_rec["exit_code"],
        "plain_timed_out": plain_rec["timed_out"],
        "instrumented_timed_out": inst_rec["timed_out"],
        "plain_stdout_bytes": plain_rec["stdout_bytes"],
        "instrumented_stdout_bytes": inst_rec["stdout_bytes"],
        "plain_stdout_sha256": plain_rec["stdout_sha256"],
        "instrumented_stdout_sha256": inst_rec["stdout_sha256"],
        "wall_delta_s": wall_delta_s,
        "wall_ratio": wall_ratio,
        "cpu_delta_s": cpu_delta_s,
        "rss_delta_kib": rss_delta_kib,
    }
    comparison_path.write_text(json.dumps(comparison, indent=2) + "\n", encoding="utf-8")
    return comparison


def run_capture(
    *,
    plain_path: Path,
    inst_path: Path,
    manifest_path: Path,
    output_dir: Path,
    provenance_path: Path | None = None,
    image_id: str | None = None,
    kill_after_s: float = DEFAULT_KILL_AFTER_S,
) -> dict[str, Any]:
    """Validate inputs, create output_dir exclusively, and execute all paired samples."""
    timeout_bin = shutil.which("timeout")
    if not timeout_bin:
        raise RuntimeError("GNU 'timeout' binary not found in PATH")

    if kill_after_s <= 0:
        raise ValueError(f"--kill-after must be > 0, got: {kill_after_s}")

    plain_bin = validate_executable(plain_path, "plain")
    inst_bin = validate_executable(inst_path, "instrumented")

    resolved_manifest = manifest_path.resolve()
    manifest_data, fixtures = load_and_validate_manifest(resolved_manifest)

    plain_sha256 = sha256_file(plain_bin)
    inst_sha256 = sha256_file(inst_bin)
    manifest_sha256 = sha256_file(resolved_manifest)

    host_info = detect_cpu_info()
    provenance = load_provenance(
        provenance_path=provenance_path,
        manifest_data=manifest_data,
        plain_bin=plain_bin,
        inst_bin=inst_bin,
        plain_sha256=plain_sha256,
        inst_sha256=inst_sha256,
        cli_image_id=image_id,
    )

    resolved_out = output_dir.resolve()
    # Reject existing output directory before creating anything or starting any child.
    if resolved_out.exists():
        raise FileExistsError(
            f"Refusing to overwrite existing output directory: {resolved_out}"
        )
    resolved_out.mkdir(parents=True, exist_ok=False)
    samples_root = resolved_out / "samples"
    samples_root.mkdir()

    full_provenance = {
        "manifest_path": str(resolved_manifest),
        "manifest_sha256": manifest_sha256,
        "host": host_info,
        **provenance,
    }
    (resolved_out / "provenance.json").write_text(
        json.dumps(full_provenance, indent=2) + "\n", encoding="utf-8"
    )

    samples: list[dict[str, Any]] = []
    comparisons: list[dict[str, Any]] = []
    order_index = 0

    tsv_path = resolved_out / "results.tsv"
    with tsv_path.open("w", newline="", encoding="utf-8") as tsv_file:
        writer = csv.writer(tsv_file, delimiter="\t", lineterminator="\n")
        writer.writerow(
            [
                "order_index",
                "fixture_id",
                "phase",
                "pair",
                "role",
                "cap_s",
                "exit_code",
                "timed_out",
                "incomplete",
                "wall_s",
                "user_s",
                "sys_s",
                "cpu_s",
                "peak_rss_kib",
                "stdout_bytes",
                "stdout_sha256",
                "stderr_bytes",
                "missing_metrics",
            ]
        )

        def record_sample(rec: dict[str, Any]) -> None:
            samples.append(rec)
            writer.writerow(
                [
                    rec["order_index"],
                    rec["fixture_id"],
                    rec["phase"],
                    rec["pair"],
                    rec["role"],
                    rec["cap_s"],
                    rec["exit_code"],
                    rec["timed_out"],
                    rec["incomplete"],
                    f"{rec['wall_s']:.6f}",
                    "" if rec["user_s"] is None else f"{rec['user_s']:.6f}",
                    "" if rec["sys_s"] is None else f"{rec['sys_s']:.6f}",
                    "" if rec["cpu_s"] is None else f"{rec['cpu_s']:.6f}",
                    "" if rec["peak_rss_kib"] is None else rec["peak_rss_kib"],
                    rec["stdout_bytes"],
                    rec["stdout_sha256"],
                    rec["stderr_bytes"],
                    ",".join(rec["missing_metrics"]),
                ]
            )
            tsv_file.flush()

        role_bins = {
            "plain": (plain_bin, plain_sha256),
            "instrumented": (inst_bin, inst_sha256),
        }

        for fixture in fixtures:
            fid = fixture["id"]
            fx_dir = samples_root / fid
            fx_dir.mkdir()

            # One warmup per role per fixture.
            for role in ("plain", "instrumented"):
                order_index += 1
                exe, exe_sha = role_bins[role]
                role_img = provenance["roles"][role]["image_id"]
                rec = run_sample(
                    timeout_bin=timeout_bin,
                    exe=exe,
                    exe_sha256=exe_sha,
                    role=role,
                    fixture=fixture,
                    phase="warmup",
                    pair=0,
                    order_index=order_index,
                    kill_after_s=kill_after_s,
                    sample_dir=fx_dir,
                    tag=f"warmup_{role}",
                    host_info=host_info,
                    image_id=role_img,
                )
                record_sample(rec)

            # Measured pairs: alternate role order across pairs.
            for pair_idx in range(1, fixture["pairs"] + 1):
                order = (
                    ["plain", "instrumented"]
                    if pair_idx % 2 == 1
                    else ["instrumented", "plain"]
                )
                pair_recs: dict[str, dict[str, Any]] = {}
                for role in order:
                    order_index += 1
                    exe, exe_sha = role_bins[role]
                    role_img = provenance["roles"][role]["image_id"]
                    rec = run_sample(
                        timeout_bin=timeout_bin,
                        exe=exe,
                        exe_sha256=exe_sha,
                        role=role,
                        fixture=fixture,
                        phase="measured",
                        pair=pair_idx,
                        order_index=order_index,
                        kill_after_s=kill_after_s,
                        sample_dir=fx_dir,
                        tag=f"pair{pair_idx}_{role}",
                        host_info=host_info,
                        image_id=role_img,
                    )
                    record_sample(rec)
                    pair_recs[role] = rec

                comp = compare_pair(
                    fixture_id=fid,
                    pair=pair_idx,
                    order=order,
                    plain_rec=pair_recs["plain"],
                    inst_rec=pair_recs["instrumented"],
                    comparison_path=fx_dir / f"pair{pair_idx}_comparison.json",
                )
                comparisons.append(comp)

    completed_samples = sum(1 for s in samples if not s["incomplete"])
    timed_out_samples = sum(1 for s in samples if s["timed_out"])
    incomplete_samples = sum(1 for s in samples if s["incomplete"])
    completed_pairs = sum(1 for c in comparisons if c["both_completed"])
    equal_pairs = sum(1 for c in comparisons if c["stdout_equal"] is True)
    mismatched_pairs = sum(1 for c in comparisons if c["stdout_equal"] is False)
    incomplete_pairs = sum(1 for c in comparisons if c["incomplete"])

    results: dict[str, Any] = {
        "provenance": full_provenance,
        "fixtures": [
            {
                "id": fx["id"],
                "path": str(fx["path"]),
                "sha256": fx["sha256"],
                "cap_s": fx["cap_s"],
                "pairs": fx["pairs"],
                "cwd": str(fx["cwd"]),
            }
            for fx in fixtures
        ],
        "samples": samples,
        "comparisons": comparisons,
        "summary": {
            "total_samples": len(samples),
            "completed_samples": completed_samples,
            "timed_out_samples": timed_out_samples,
            "incomplete_samples": incomplete_samples,
            "total_pairs": len(comparisons),
            "completed_pairs": completed_pairs,
            "equal_pairs": equal_pairs,
            "mismatched_pairs": mismatched_pairs,
            "incomplete_pairs": incomplete_pairs,
        },
    }
    (resolved_out / "results.json").write_text(
        json.dumps(results, indent=2) + "\n", encoding="utf-8"
    )
    return results


def _write_synthetic_binary(path: Path, role: str, invocation_log: Path) -> None:
    """Create a deterministic synthetic executable for --smoke verification."""
    script = f"""#!{sys.executable}
import json
import sys
import time
from pathlib import Path

LOG_PATH = Path({str(invocation_log)!r})
ROLE = {role!r}

with LOG_PATH.open("a", encoding="utf-8") as logf:
    logf.write(json.dumps({{"role": ROLE, "argv": sys.argv}}) + "\\n")

if len(sys.argv) < 3 or sys.argv[1] != "--wam":
    sys.stderr.write(f"invalid args for {{ROLE}}: {{sys.argv}}\\n")
    sys.stderr.flush()
    sys.exit(2)

fixture_text = Path(sys.argv[2]).read_text(encoding="utf-8").strip()

if fixture_text == "mode=pass":
    # Deterministic bounded CPU + RSS work so wait4 metrics are populated.
    buf = bytearray(2 * 1024 * 1024)
    buf[0] = 1
    buf[-1] = 2
    acc = sum(range(150000))
    sys.stdout.write(f"PASS:{{acc}}:{{len(buf)}}\\n")
    sys.stdout.flush()
    sys.stderr.write(f"STDERR:{{ROLE}}:pass\\n")
    sys.stderr.flush()
    sys.exit(0)
elif fixture_text == "mode=timeout":
    sys.stdout.write(f"PARTIAL_STDOUT:{{ROLE}}\\n")
    sys.stdout.flush()
    sys.stderr.write(f"PARTIAL_STDERR:{{ROLE}}\\n")
    sys.stderr.flush()
    time.sleep(10)
    sys.exit(0)
elif fixture_text == "mode=mismatch":
    payload = "alpha" if ROLE == "plain" else "beta"
    sys.stdout.write(f"OUT:{{payload}}\\n")
    sys.stdout.flush()
    sys.stderr.write(f"STDERR:{{ROLE}}:mismatch\\n")
    sys.stderr.flush()
    sys.exit(0)
else:
    sys.stderr.write(f"unknown fixture mode: {{fixture_text}}\\n")
    sys.stderr.flush()
    sys.exit(3)
"""
    path.write_text(script, encoding="utf-8")
    path.chmod(path.stat().st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)


def run_smoke(output_dir: Path | None = None, kill_after_s: float = 1.0) -> int:
    """Run deterministic self-verification using synthetic binaries."""
    with tempfile.TemporaryDirectory(prefix="wam-profile-smoke-") as tmp_str:
        tmp = Path(tmp_str)
        bin_dir = tmp / "bin"
        fx_dir = tmp / "fixtures"
        bin_dir.mkdir()
        fx_dir.mkdir()

        invocation_log = tmp / "invocations.jsonl"
        plain_bin = bin_dir / "synthetic-plain"
        inst_bin = bin_dir / "synthetic-inst"
        _write_synthetic_binary(plain_bin, "plain", invocation_log)
        _write_synthetic_binary(inst_bin, "instrumented", invocation_log)

        pass_fx = fx_dir / "pass.metta"
        timeout_fx = fx_dir / "timeout.metta"
        mismatch_fx = fx_dir / "mismatch.metta"
        pass_fx.write_text("mode=pass\n", encoding="utf-8")
        timeout_fx.write_text("mode=timeout\n", encoding="utf-8")
        mismatch_fx.write_text("mode=mismatch\n", encoding="utf-8")

        manifest_path = tmp / "manifest.json"
        manifest_path.write_text(
            json.dumps(
                {
                    "fixtures": [
                        {
                            "id": "smoke-pass",
                            "path": "fixtures/pass.metta",
                            "cap_s": 5,
                            "pairs": 3,
                        },
                        {
                            "id": "smoke-timeout",
                            "path": "fixtures/timeout.metta",
                            "cap_s": 1,
                            "pairs": 1,
                        },
                        {
                            "id": "smoke-mismatch",
                            "path": "fixtures/mismatch.metta",
                            "cap_s": 5,
                            "pairs": 1,
                        },
                    ]
                },
                indent=2,
            ),
            encoding="utf-8",
        )

        provenance_path = tmp / "provenance.json"
        provenance_path.write_text(
            json.dumps(
                {
                    "plain": {
                        "image_id": "smoke-image-plain-v1",
                        "app_rev": "smoke-app-rev-0001",
                        "core_rev": "smoke-core-rev-0001",
                        "toolchain": "synthetic-python",
                        "build_flags": ["--smoke"],
                        "source_diff": None,
                    },
                    "instrumented": {
                        "image_id": "smoke-image-inst-v1",
                        "app_rev": "smoke-app-rev-0001",
                        "core_rev": "smoke-core-rev-0001",
                        "toolchain": "synthetic-python",
                        "build_flags": ["--smoke", "--instrumented"],
                        "source_diff": "--- a/x\n+++ b/x\n",
                        "diff_artifact_hash": sha256_bytes(b"--- a/x\n+++ b/x\n"),
                    },
                },
                indent=2,
            ),
            encoding="utf-8",
        )

        # 1. Existing output directory must be rejected BEFORE any child starts.
        existing_out = tmp / "already-exists"
        existing_out.mkdir()
        rejected = False
        try:
            run_capture(
                plain_path=plain_bin,
                inst_path=inst_bin,
                manifest_path=manifest_path,
                output_dir=existing_out,
                provenance_path=provenance_path,
                kill_after_s=kill_after_s,
            )
        except FileExistsError:
            rejected = True
        assert rejected, "Expected FileExistsError for existing output directory"
        assert not invocation_log.exists(), "Child ran despite existing output directory"

        # 2. Execute full synthetic matrix.
        smoke_out = output_dir if output_dir is not None else (tmp / "smoke-out")
        results = run_capture(
            plain_path=plain_bin,
            inst_path=inst_bin,
            manifest_path=manifest_path,
            output_dir=smoke_out,
            provenance_path=provenance_path,
            kill_after_s=kill_after_s,
        )

        invocations = [
            json.loads(line)
            for line in invocation_log.read_text(encoding="utf-8").splitlines()
            if line.strip()
        ]
        samples = results["samples"]
        comparisons = results["comparisons"]

        # Expected samples:
        # smoke-pass: 2 warmups + 3*2 measured = 8
        # smoke-timeout: 2 warmups + 1*2 measured = 4
        # smoke-mismatch: 2 warmups + 1*2 measured = 4
        # Total = 16 invocations, 1 per sample.
        assert len(samples) == 16, f"Expected 16 samples, got {len(samples)}"
        assert len(invocations) == 16, f"Expected 16 child invocations, got {len(invocations)}"

        pass_measured = [
            s for s in samples if s["fixture_id"] == "smoke-pass" and s["phase"] == "measured"
        ]
        assert [(s["pair"], s["role"]) for s in pass_measured] == [
            (1, "plain"),
            (1, "instrumented"),
            (2, "instrumented"),
            (2, "plain"),
            (3, "plain"),
            (3, "instrumented"),
        ], f"Unexpected pair order: {pass_measured}"
        assert all(s["exit_code"] == 0 and not s["timed_out"] and not s["incomplete"] for s in pass_measured)

        # Verify invocation log matches recorded sample order & child_argv 1:1.
        for sample, inv in zip(samples, invocations):
            assert inv["role"] == sample["role"]
            assert inv["argv"] == sample["child_argv"]
            assert sample["argv"][0].endswith("timeout")
            assert sample["argv"][-3:] == sample["child_argv"]

        # Verify timeout samples return 124, retain partial stdout/stderr, and are incomplete.
        timeout_samples = [s for s in samples if s["fixture_id"] == "smoke-timeout"]
        assert len(timeout_samples) == 4
        for s in timeout_samples:
            assert s["exit_code"] == 124, f"Expected 124, got {s['exit_code']}"
            assert s["timed_out"] is True
            assert s["incomplete"] is True
            so_text = Path(s["stdout_path"]).read_text(encoding="utf-8")
            se_text = Path(s["stderr_path"]).read_text(encoding="utf-8")
            assert f"PARTIAL_STDOUT:{s['role']}" in so_text
            assert f"PARTIAL_STDERR:{s['role']}" in se_text

        # Verify wait4 resource metrics and hashes/provenance.
        plain_sha = sha256_file(plain_bin)
        inst_sha = sha256_file(inst_bin)
        assert results["provenance"]["roles"]["plain"]["image_id"] == "smoke-image-plain-v1"
        assert results["provenance"]["roles"]["instrumented"]["image_id"] == "smoke-image-inst-v1"
        assert results["provenance"]["roles"]["plain"]["image_id"] != plain_sha
        assert results["provenance"]["roles"]["instrumented"]["image_id"] != inst_sha
        assert results["provenance"]["roles"]["plain"]["missing_fields"] == []
        assert results["provenance"]["roles"]["instrumented"]["missing_fields"] == []

        for s in samples:
            assert s["wall_s"] > 0
            assert s["user_s"] is not None and s["user_s"] >= 0
            assert s["sys_s"] is not None and s["sys_s"] >= 0
            assert s["cpu_s"] is not None and s["cpu_s"] >= 0
            assert s["peak_rss_kib"] is not None and s["peak_rss_kib"] > 0
            expected_bin_sha = plain_sha if s["role"] == "plain" else inst_sha
            assert s["binary_sha256"] == expected_bin_sha
            assert Path(s["input_path"]).exists()
            assert s["input_sha256"] == sha256_file(Path(s["input_path"]))
            assert s["cwd"] == str(tmp.resolve())

        # Verify comparisons.
        pass_comps = [c for c in comparisons if c["fixture_id"] == "smoke-pass"]
        assert len(pass_comps) == 3
        assert all(c["both_completed"] and c["stdout_equal"] is True and not c["incomplete"] for c in pass_comps)

        timeout_comps = [c for c in comparisons if c["fixture_id"] == "smoke-timeout"]
        assert len(timeout_comps) == 1
        assert timeout_comps[0]["incomplete"] is True
        assert timeout_comps[0]["stdout_equal"] is None

        mismatch_comps = [c for c in comparisons if c["fixture_id"] == "smoke-mismatch"]
        assert len(mismatch_comps) == 1
        assert mismatch_comps[0]["both_completed"] is True
        assert mismatch_comps[0]["stdout_equal"] is False
        assert mismatch_comps[0]["first_mismatch_offset"] == 4

        summary = results["summary"]
        print(
            "SMOKE PASS: "
            f"samples={summary['total_samples']} "
            f"(completed={summary['completed_samples']}, timed_out={summary['timed_out_samples']}), "
            f"pairs={summary['total_pairs']} "
            f"(equal={summary['equal_pairs']}, mismatched={summary['mismatched_pairs']}, "
            f"incomplete={summary['incomplete_pairs']}), "
            f"existing_dir_rejected=True"
        )
    return 0


def build_arg_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="WAM Profile Capture Harness (Ticket 15)",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=(
            "Examples:\n"
            "  python3 diagnostics/full-profile/run.py \\\n"
            "    --plain /path/to/plain-bin \\\n"
            "    --instrumented /path/to/inst-bin \\\n"
            "    --manifest manifest.json \\\n"
            "    --provenance provenance.json \\\n"
            "    --output-dir /tmp/profile-run-1\n\n"
            "  python3 diagnostics/full-profile/run.py --smoke\n"
        ),
    )
    parser.add_argument("--plain", type=Path, help="Path to the plain (reference) binary")
    parser.add_argument(
        "--instrumented", type=Path, help="Path to the instrumented binary"
    )
    parser.add_argument("--manifest", type=Path, help="Path to the JSON manifest file")
    parser.add_argument(
        "--output-dir",
        type=Path,
        help="New output directory for captured outputs and metrics (created exclusively)",
    )
    parser.add_argument(
        "--provenance",
        type=Path,
        default=None,
        help="Optional explicit JSON file containing build provenance per role",
    )
    parser.add_argument(
        "--image-id",
        default=None,
        help="Explicit container/image ID (distinct from binary hashes)",
    )
    parser.add_argument(
        "--kill-after",
        type=float,
        default=DEFAULT_KILL_AFTER_S,
        help=f"Bounded SIGKILL grace period in seconds after SIGTERM (default: {DEFAULT_KILL_AFTER_S})",
    )
    parser.add_argument(
        "--smoke",
        action="store_true",
        help="Run self-contained smoke verification with deterministic synthetic children",
    )
    return parser


def main() -> int:
    parser = build_arg_parser()
    args = parser.parse_args()

    if args.smoke:
        try:
            return run_smoke(output_dir=args.output_dir, kill_after_s=args.kill_after)
        except (ValueError, FileExistsError, RuntimeError, AssertionError) as exc:
            print(f"SMOKE FAILED: {exc}", file=sys.stderr)
            return 1

    missing = [
        flag
        for flag, val in (
            ("--plain", args.plain),
            ("--instrumented", args.instrumented),
            ("--manifest", args.manifest),
            ("--output-dir", args.output_dir),
        )
        if val is None
    ]
    if missing:
        parser.error(f"the following arguments are required: {', '.join(missing)}")

    try:
        results = run_capture(
            plain_path=args.plain,
            inst_path=args.instrumented,
            manifest_path=args.manifest,
            output_dir=args.output_dir,
            provenance_path=args.provenance,
            image_id=args.image_id,
            kill_after_s=args.kill_after,
        )
    except (ValueError, FileExistsError, RuntimeError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1

    summary = results["summary"]
    print(
        f"Capture complete: samples={summary['total_samples']} "
        f"(completed={summary['completed_samples']}, timed_out={summary['timed_out_samples']}, "
        f"incomplete={summary['incomplete_samples']}), "
        f"pairs={summary['total_pairs']} (equal={summary['equal_pairs']}, "
        f"mismatched={summary['mismatched_pairs']}, incomplete={summary['incomplete_pairs']})"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
