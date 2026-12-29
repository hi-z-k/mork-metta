#!/usr/bin/env python3
"""Execute a PROTOCOL.md section 3.4 replacement plan without touching primary data.

The runner is additive: it consumes a plan produced by ``replacement_plan.py``,
reuses ``runner.run_once`` for process-group/affinity/wait4 execution and
``checker.check_sample`` for verdicts, and writes every replacement artifact into
a brand-new exclusive output directory.

Key guarantees:

* The plan, manifest, primary results, and release binary are hash-pinned before
  any child process starts.
* One per-backend warmup (``pair = 0``) is run for every selected case.
* Replacement blocks are executed in the plan's deterministic order, which
  preserves the original one ``vm-first`` / one ``wam-first`` balance.
* A host-wide ``/proc/loadavg`` 1-minute value of ``>= 2.0`` stops the run
  cleanly before the next block; the unfinished plan, progress, and all samples
  collected so far remain on disk.  There is no retry loop.
* JSONL records are appended, flushed, and fsynced one sample at a time; raw
  stdout/stderr files, failures, timeouts, and crashes are preserved.
"""

from __future__ import annotations

import argparse
import csv
import json
import os
import platform
import signal
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable

sys.path.insert(0, str(Path(__file__).resolve().parent))
import checker
import runner

SCHEMA_VERSION = "replacement-run-v1"
PREFLIGHT_LOADAVG_MAX = 2.0
EXIT_OK = 0
EXIT_VALIDATION = 2
EXIT_PREFLIGHT_UNQUIET = 3
EXIT_INTERRUPTED = 130

REPLACEMENT_TSV_HEADER = [
    "replacement_id",
    "replacement_kind",
    "case_id",
    "sample_kind",
    "is_warmup",
    "replacement_pair",
    "original_pair",
    "original_block_id",
    "order_mode",
    "backend",
    "cap_s",
    "exit_code",
    "timed_out",
    "termination_signal",
    "verdict",
    "ok",
    "wall_s",
    "user_s",
    "sys_s",
    "cpu_s",
    "rss_kib",
    "loadavg_1m_pre",
    "stdout_sha256",
    "detail",
]


# ---------------------------------------------------------------------------
# Validation and environment
# ---------------------------------------------------------------------------


def _sha256(path: Path) -> str:
    return runner.sha256_file(Path(path))


def load_plan(path: Path, expected_sha256: str | None = None) -> tuple[dict[str, Any], str]:
    """Load a plan and optionally enforce its SHA-256 pin."""
    plan_path = Path(path)
    plan = json.loads(plan_path.read_text(encoding="utf-8"))
    if not isinstance(plan, dict):
        raise ValueError("Plan root is not a JSON object")
    if plan.get("schema_version") != "replacement-plan-v1":
        raise ValueError(f"Unexpected plan schema_version: {plan.get('schema_version')!r}")
    actual_sha = _sha256(plan_path)
    if expected_sha256 is not None and actual_sha != expected_sha256:
        raise ValueError(
            f"Plan SHA-256 mismatch: expected {expected_sha256}, got {actual_sha}"
        )
    return plan, actual_sha


def verify_plan_inputs(plan: dict[str, Any]) -> dict[str, Any]:
    """Verify pinned manifest, primary results, and binary before any execution."""
    inputs = plan.get("inputs")
    if not isinstance(inputs, dict):
        raise ValueError("Plan inputs are missing")
    manifest_info = inputs.get("manifest", {})
    results_info = inputs.get("primary_results", {})
    binary_info = inputs.get("binary", {})

    manifest_path = Path(str(manifest_info.get("path", "")))
    results_path = Path(str(results_info.get("path", "")))
    binary_candidates = [
        Path(str(c))
        for c in (
            binary_info.get("path"),
            binary_info.get("container_path"),
            binary_info.get("host_path"),
        )
        if c
    ]
    binary_path = next((p for p in binary_candidates if p.is_file()), None)
    for label, path in (
        ("manifest", manifest_path),
        ("primary results", results_path),
        ("release binary", binary_path),
    ):
        if path is None or not str(path) or not path.is_file():
            raise FileNotFoundError(f"Pinned {label} is missing: {path}")

    for label, path, expected in (
        ("manifest", manifest_path, manifest_info.get("sha256")),
        ("primary results", results_path, results_info.get("sha256")),
        ("release binary", binary_path, binary_info.get("sha256")),
    ):
        actual = _sha256(path)
        if not isinstance(expected, str) or actual != expected:
            raise ValueError(f"{label} SHA-256 mismatch: expected {expected}, got {actual}")

    return {
        "manifest_path": manifest_path,
        "manifest_sha256": _sha256(manifest_path),
        "results_path": results_path,
        "results_sha256": _sha256(results_path),
        "binary_path": binary_path,
        "binary_sha256": _sha256(binary_path),
    }


def preflight_quiet(
    loadavg_fn: Callable[[], tuple[float, float, float]] = runner.read_loadavg,
    threshold: float = PREFLIGHT_LOADAVG_MAX,
) -> dict[str, Any]:
    """Return a preflight snapshot; quiet means 1-minute load average < threshold."""
    load1, load5, load15 = loadavg_fn()
    load1 = float(load1)
    return {
        "loadavg_1m": load1,
        "loadavg_5m": float(load5),
        "loadavg_15m": float(load15),
        "threshold": float(threshold),
        "quiet": load1 < float(threshold),
        "checked_at_utc": datetime.now(timezone.utc).isoformat(),
    }


def validate_plan_schedule(plan: dict[str, Any]) -> None:
    """Reject a plan whose replacement blocks are unbalanced or internally inconsistent."""
    cases = plan.get("cases")
    if not isinstance(cases, list):
        raise ValueError("Plan cases must be a list")
    seen_ids: set[str] = set()
    for case in cases:
        cid = str(case.get("case_id"))
        kind = case.get("replacement_kind")
        expected_pairs = int(case.get("expected_pairs", 0))
        warmups = case.get("warmup", {}).get("entries", [])
        if sorted((w.get("backend"), w.get("replacement_pair"), w.get("is_warmup", True)) for w in warmups) != [
            ("vm", 0, True),
            ("wam", 0, True),
        ]:
            raise ValueError(f"{cid}: expected exactly one vm and one wam warmup at pair 0")
        blocks = case.get("blocks")
        if not isinstance(blocks, list) or not blocks:
            raise ValueError(f"{cid}: no replacement blocks")
        if kind == "whole_cell_repeat":
            if len(blocks) != 1 or case.get("whole_cell_repeat") is not True:
                raise ValueError(f"{cid}: whole-cell repeat must have exactly one block")
            entries = blocks[0].get("entries", [])
            if len(entries) != 2 * expected_pairs:
                raise ValueError(f"{cid}: whole-cell repeat must cover all {expected_pairs} pairs")
        elif kind == "block_replacement":
            for block in blocks:
                pairs = [int(p) for p in block.get("original_pairs", [])]
                modes = [str(m) for m in block.get("block_balance", {}).get("order_modes", [])]
                if len(pairs) == 2:
                    if sorted(modes) != ["vm-first", "wam-first"]:
                        raise ValueError(
                            f"{cid} block {block.get('block_id')}: unbalanced order modes {modes!r}"
                        )
                    if block.get("block_balance", {}).get("balanced") is not True:
                        raise ValueError(f"{cid} block {block.get('block_id')}: not marked balanced")
                elif len(pairs) == 1:
                    pass
                else:
                    raise ValueError(f"{cid}: replacement block must contain 1 or 2 pairs")
        else:
            raise ValueError(f"{cid}: unknown replacement_kind {kind!r}")

        for block in blocks:
            entries = block.get("entries", [])
            by_pair: dict[int, list[str]] = {}
            for entry in entries:
                rid = str(entry.get("replacement_id"))
                if not rid or rid in seen_ids:
                    raise ValueError(f"{cid}: duplicate or empty replacement_id {rid!r}")
                seen_ids.add(rid)
                pair = int(entry.get("replacement_pair"))
                if pair < 1:
                    raise ValueError(f"{cid}: replacement_pair must be >= 1 for measured samples")
                by_pair.setdefault(pair, []).append(str(entry.get("backend")))
                mode = entry.get("order_mode")
                expected_order = ("vm", "wam") if mode == "vm-first" else ("wam", "vm")
                if str(entry.get("backend")) not in expected_order:
                    raise ValueError(f"{cid}: backend does not match order_mode {mode!r}")
            for pair, backends in by_pair.items():
                if sorted(backends) != ["vm", "wam"]:
                    raise ValueError(f"{cid}: replacement pair {pair} must contain vm and wam")
            if kind == "block_replacement":
                modes = [str(e.get("order_mode")) for e in entries if e.get("backend") == "vm"]
                expected_modes = [str(m) for m in block.get("block_balance", {}).get("order_modes", [])]
                if modes != expected_modes:
                    raise ValueError(
                        f"{cid} block {block.get('block_id')}: entry order modes {modes!r} "
                        f"do not match plan modes {expected_modes!r}"
                    )


def create_output_dir(path: Path) -> Path:
    """Create a new exclusive output directory and its raw/ subdirectory."""
    out = Path(path)
    if out.exists():
        raise FileExistsError(f"Refusing to overwrite existing output directory: {out}")
    out.parent.mkdir(parents=True, exist_ok=True)
    out.mkdir(exist_ok=False)
    (out / "raw").mkdir()
    return out


def _sample_tag(entry: dict[str, Any]) -> str:
    rid = str(entry["replacement_id"])
    return rid.replace("::", "__").replace("/", "_").replace(" ", "_")


def _append_jsonl(jsonl_file, record: dict[str, Any]) -> None:
    """Append one record, flush it, and fsync it immediately."""
    jsonl_file.write(json.dumps(record, sort_keys=True) + "\n")
    jsonl_file.flush()
    os.fsync(jsonl_file.fileno())


def _append_tsv(tsv_writer, tsv_file, rec: dict[str, Any]) -> None:
    tsv_writer.writerow(
        [
            rec["replacement_id"],
            rec["replacement_kind"],
            rec["case_id"],
            rec["sample_kind"],
            rec["is_warmup"],
            rec["replacement_pair"],
            rec["original_pair"] if rec["original_pair"] is not None else "",
            rec["original_block_id"] if rec["original_block_id"] is not None else "",
            rec["order_mode"],
            rec["backend"],
            rec["cap_s"],
            rec["exit_code"],
            rec["timed_out"],
            rec["termination_signal"] or "",
            rec["verdict"],
            rec["ok"],
            f"{rec['wall_s']:.6f}",
            f"{rec['user_s']:.6f}",
            f"{rec['sys_s']:.6f}",
            f"{rec['cpu_s']:.6f}",
            rec["rss_kib"],
            rec["loadavg_1m_pre"],
            rec["stdout_sha256"],
            rec["detail"],
        ]
    )
    tsv_file.flush()
    os.fsync(tsv_file.fileno())


def _execute_one(
    *,
    entry: dict[str, Any],
    plan_case: dict[str, Any],
    manifest_case: dict[str, Any],
    sample_kind: str,
    is_warmup: bool,
    case_index: int,
    block_index: int | None,
    raw_dir: Path,
    cwd: Path,
    affinity: list[int],
    grace_s: float,
) -> dict[str, Any]:
    """Run one sample via runner.run_once and classify it with checker.check_sample."""
    backend = str(entry["backend"])
    cap_s = float(manifest_case["cap_s"])
    rec = runner.run_once(
        manifest_case["commands"][backend],
        cwd,
        raw_dir,
        _sample_tag(entry),
        cap_s=cap_s,
        kill_grace_s=grace_s,
        cpu_affinity=affinity,
    )
    stdout_text = rec.pop("stdout_text")
    stderr_text = rec.pop("stderr_text")
    ok, verdict, detail = checker.check_sample(
        manifest_case,
        backend,
        rec["exit_code"],
        stdout_text,
        stderr_text,
        timed_out=rec["timed_out"],
    )
    rec.update(
        {
            "replacement_id": entry["replacement_id"],
            "replacement_kind": plan_case["replacement_kind"],
            "plan_case_index": case_index,
            "plan_block_index": block_index,
            "case_id": manifest_case["id"],
            "group": manifest_case.get("group"),
            "category": manifest_case.get("category"),
            "sample_kind": sample_kind,
            "is_warmup": is_warmup,
            "pair": int(entry["replacement_pair"]),
            "replacement_pair": int(entry["replacement_pair"]),
            "original_pair": entry.get("original_pair"),
            "original_block_id": entry.get("original_block_id"),
            "order_mode": entry["order_mode"],
            "backend": backend,
            "ok": ok,
            "verdict": verdict,
            "detail": detail,
            "block_flagged_samples": entry.get("block_flagged_samples", []),
        }
    )
    return rec


def _environment() -> dict[str, Any]:
    return {
        "machine": platform.machine(),
        "platform": platform.platform(),
        "python_version": platform.python_version(),
        "cpu_count": os.cpu_count(),
        "hostname": platform.node(),
        "scaling_governor": runner.read_governor(),
        "pid": os.getpid(),
    }


def _write_progress(
    out_dir: Path,
    meta: dict[str, Any],
    *,
    status: str,
    completed_case_ids: list[str],
    pending_case_ids: list[str],
    current_case_id: str | None,
    current_block_index: int | None,
    pending_block_ids: list[int],
    completed_samples: int,
    preflight: dict[str, Any] | None,
    stop_reason: str | None = None,
) -> None:
    payload = {
        **meta,
        "status": status,
        "stop_reason": stop_reason,
        "completed_case_ids": completed_case_ids,
        "pending_case_ids": pending_case_ids,
        "current_case_id": current_case_id,
        "current_block_index": current_block_index,
        "pending_block_ids": pending_block_ids,
        "completed_samples": completed_samples,
        "last_preflight": preflight,
        "updated_at_utc": datetime.now(timezone.utc).isoformat(),
    }
    runner.atomic_write_json(out_dir / "plan_progress.json", payload)


def _pending_blocks(case_plan: dict[str, Any], current_block_index: int | None) -> list[int]:
    blocks = case_plan.get("blocks", [])
    if current_block_index is None:
        return [int(i) for i in range(len(blocks))]
    return [int(i) for i in range(current_block_index, len(blocks))]


def execute_plan(
    plan: dict[str, Any],
    *,
    plan_path: Path,
    plan_sha256: str,
    output_dir: Path,
    cwd: Path = Path("/repo"),
    loadavg_fn: Callable[[], tuple[float, float, float]] = runner.read_loadavg,
    quiet_threshold: float | None = None,
    dry_run: bool = False,
) -> int:
    """Execute a validated plan into a new exclusive output directory."""
    validate_plan_schedule(plan)
    pins = verify_plan_inputs(plan)
    manifest_path = pins["manifest_path"]
    binary_path = pins["binary_path"]
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    cases_by_id = {str(c["id"]): c for c in manifest.get("cases", [])}
    threshold = float(
        quiet_threshold
        if quiet_threshold is not None
        else plan.get("preflight", {}).get("max_loadavg_1m_exclusive", PREFLIGHT_LOADAVG_MAX)
    )

    plan_cases = list(plan.get("cases", []))
    if dry_run:
        print(
            f"DRY-RUN OK: plan_sha256={plan_sha256[:12]}.. manifest_sha256={pins['manifest_sha256'][:12]}.. "
            f"binary_sha256={pins['binary_sha256'][:12]}.. selected_cases={len(plan_cases)} "
            f"selected_blocks={plan['summary']['selected_block_count']} "
            f"measured_samples={plan['summary']['planned_measured_sample_count']}"
        )
        return EXIT_OK

    out_dir = create_output_dir(output_dir)
    raw_dir = out_dir / "raw"
    runner.atomic_write_json(out_dir / "replacement_plan.json", plan)

    started_at = datetime.now(timezone.utc).isoformat()
    meta = {
        "schema_version": SCHEMA_VERSION,
        "plan_path": str(Path(plan_path).resolve()),
        "plan_sha256": plan_sha256,
        "manifest_path": str(manifest_path),
        "manifest_sha256": pins["manifest_sha256"],
        "primary_results_path": str(pins["results_path"]),
        "primary_results_sha256": pins["results_sha256"],
        "binary_path": str(binary_path),
        "binary_sha256": pins["binary_sha256"],
        "protocol_version": plan.get("inputs", {}).get("manifest", {}).get("protocol_version"),
        "primary_run_status": plan.get("inputs", {}).get("run_metadata", {}).get("run_status"),
        "cwd": str(cwd),
        "output_dir": str(out_dir.resolve()),
        "preflight_threshold": threshold,
        "selected_case_ids": [str(c["case_id"]) for c in plan_cases],
        "environment": _environment(),
        "started_at_utc": started_at,
    }
    runner.atomic_write_json(out_dir / "replacement_run_metadata.json", meta)

    samples: list[dict[str, Any]] = []
    completed_case_ids: list[str] = []
    status = "running"
    exit_code = EXIT_OK
    stop_reason: str | None = None
    last_preflight: dict[str, Any] | None = None
    last_current_case: str | None = None
    last_current_block: int | None = None
    last_pending_blocks: list[int] = []

    def _known_pending() -> list[str]:
        done = set(completed_case_ids)
        return [str(c["case_id"]) for c in plan_cases if str(c["case_id"]) not in done]

    _write_progress(
        out_dir,
        meta,
        status=status,
        completed_case_ids=list(completed_case_ids),
        pending_case_ids=_known_pending(),
        current_case_id=None,
        current_block_index=None,
        pending_block_ids=[],
        completed_samples=0,
        preflight=None,
    )

    prev_sigterm = signal.getsignal(signal.SIGTERM)

    def _on_sigterm(_signum, _frame) -> None:
        raise KeyboardInterrupt("SIGTERM received")

    signal.signal(signal.SIGTERM, _on_sigterm)
    try:
        with (out_dir / "results.jsonl").open("x", encoding="utf-8") as jsonl_f, (
            out_dir / "results.tsv"
        ).open("x", newline="", encoding="utf-8") as tsv_f:
            writer = csv.writer(tsv_f, delimiter="\t", lineterminator="\n")
            writer.writerow(REPLACEMENT_TSV_HEADER)
            tsv_f.flush()

            for case_index, plan_case in enumerate(plan_cases):
                cid = str(plan_case["case_id"])
                manifest_case = cases_by_id.get(cid)
                if manifest_case is None:
                    raise ValueError(f"Plan case {cid!r} is absent from the pinned manifest")
                if int(manifest_case["cap_s"]) != int(plan_case["cap_s"]):
                    raise ValueError(
                        f"{cid}: plan cap_s={plan_case['cap_s']} differs from manifest cap_s={manifest_case['cap_s']}"
                    )
                runner.verify_case_inputs(manifest_case, binary_path)
                affinity = list(manifest_case.get("cpu_affinity", plan.get("environment", {}).get("cpu_affinity", [0])))
                grace_s = float(
                    manifest_case.get(
                        "kill_grace_s", plan.get("environment", {}).get("kill_grace_s", 5.0)
                    )
                )

                last_preflight = preflight_quiet(loadavg_fn, threshold)
                if not last_preflight["quiet"]:
                    status = "stopped_unquiet_preflight"
                    stop_reason = (
                        f"loadavg_1m={last_preflight['loadavg_1m']:.2f} >= {threshold:.2f} "
                        f"before warmup of {cid}"
                    )
                    exit_code = EXIT_PREFLIGHT_UNQUIET
                    last_current_case = cid
                    last_current_block = None
                    last_pending_blocks = _pending_blocks(plan_case, None)
                    _write_progress(
                        out_dir,
                        meta,
                        status=status,
                        completed_case_ids=list(completed_case_ids),
                        pending_case_ids=_known_pending(),
                        current_case_id=cid,
                        current_block_index=None,
                        pending_block_ids=_pending_blocks(plan_case, None),
                        completed_samples=len(samples),
                        preflight=last_preflight,
                        stop_reason=stop_reason,
                    )
                    break

                blocked = False
                for warm_entry in plan_case.get("warmup", {}).get("entries", []):
                    rec = _execute_one(
                        entry=warm_entry,
                        plan_case=plan_case,
                        manifest_case=manifest_case,
                        sample_kind="warmup",
                        is_warmup=True,
                        case_index=case_index,
                        block_index=None,
                        raw_dir=raw_dir,
                        cwd=cwd,
                        affinity=affinity,
                        grace_s=grace_s,
                    )
                    samples.append(rec)
                    _append_jsonl(jsonl_f, rec)
                    _append_tsv(writer, tsv_f, rec)
                    print(
                        f"{cid}\twarmup\t{warm_entry['backend']}\t{rec['verdict']}\t"
                        f"wall={rec['wall_s']:.4f}s\tload={rec['loadavg_1m_pre']}",
                        flush=True,
                    )

                for block_index, block in enumerate(plan_case.get("blocks", [])):
                    last_preflight = preflight_quiet(loadavg_fn, threshold)
                    if not last_preflight["quiet"]:
                        status = "stopped_unquiet_preflight"
                        stop_reason = (
                            f"loadavg_1m={last_preflight['loadavg_1m']:.2f} >= {threshold:.2f} "
                            f"before {cid} plan block {block_index} "
                            f"(original block {block.get('block_id')})"
                        )
                        exit_code = EXIT_PREFLIGHT_UNQUIET
                        blocked = True
                        last_current_case = cid
                        last_current_block = block_index
                        last_pending_blocks = _pending_blocks(plan_case, block_index)
                        _write_progress(
                            out_dir,
                            meta,
                            status=status,
                            completed_case_ids=list(completed_case_ids),
                            pending_case_ids=_known_pending(),
                            current_case_id=cid,
                            current_block_index=block_index,
                            pending_block_ids=_pending_blocks(plan_case, block_index),
                            completed_samples=len(samples),
                            preflight=last_preflight,
                            stop_reason=stop_reason,
                        )
                        break

                    runner.verify_case_inputs(manifest_case, binary_path)
                    last_current_case = cid
                    last_current_block = block_index
                    last_pending_blocks = _pending_blocks(plan_case, block_index)
                    for entry in block.get("entries", []):
                        rec = _execute_one(
                            entry=entry,
                            plan_case=plan_case,
                            manifest_case=manifest_case,
                            sample_kind="measured",
                            is_warmup=False,
                            case_index=case_index,
                            block_index=block_index,
                            raw_dir=raw_dir,
                            cwd=cwd,
                            affinity=affinity,
                            grace_s=grace_s,
                        )
                        samples.append(rec)
                        _append_jsonl(jsonl_f, rec)
                        _append_tsv(writer, tsv_f, rec)
                        print(
                            f"{cid}\tblock{block_index}\tp{rec['replacement_pair']}\t"
                            f"orig-p{rec['original_pair']}\t{rec['backend']}\t{rec['verdict']}\t"
                            f"wall={rec['wall_s']:.4f}s\tload={rec['loadavg_1m_pre']}",
                            flush=True,
                        )
                    _write_progress(
                        out_dir,
                        meta,
                        status="running",
                        completed_case_ids=list(completed_case_ids),
                        pending_case_ids=_known_pending(),
                        current_case_id=cid,
                        current_block_index=block_index,
                        pending_block_ids=_pending_blocks(plan_case, block_index + 1),
                        completed_samples=len(samples),
                        preflight=last_preflight,
                    )

                if blocked:
                    break
                completed_case_ids.append(cid)
                last_current_case = None
                last_current_block = None
                last_pending_blocks = []
                _write_progress(
                    out_dir,
                    meta,
                    status="running",
                    completed_case_ids=list(completed_case_ids),
                    pending_case_ids=_known_pending(),
                    current_case_id=None,
                    current_block_index=None,
                    pending_block_ids=[],
                    completed_samples=len(samples),
                    preflight=last_preflight,
                )

            if exit_code == EXIT_OK:
                status = "completed"
    except KeyboardInterrupt:
        status = "interrupted"
        exit_code = EXIT_INTERRUPTED
        stop_reason = "SIGTERM/SIGINT received"
    except BaseException as exc:
        status = "aborted_exception"
        exit_code = EXIT_VALIDATION
        stop_reason = f"{type(exc).__name__}: {exc}"
        raise
    finally:
        signal.signal(signal.SIGTERM, prev_sigterm)
        finished = {
            **meta,
            "status": status,
            "stop_reason": stop_reason,
            "completed_at_utc": datetime.now(timezone.utc).isoformat(),
            "completed_case_ids": completed_case_ids,
            "pending_case_ids": _known_pending(),
            "completed_samples": len(samples),
            "samples": samples,
        }
        runner.atomic_write_json(out_dir / "results.json", finished)
        _write_progress(
            out_dir,
            meta,
            status=status,
            completed_case_ids=list(completed_case_ids),
            pending_case_ids=_known_pending(),
            current_case_id=last_current_case,
            current_block_index=last_current_block,
            pending_block_ids=list(last_pending_blocks),
            completed_samples=len(samples),
            preflight=last_preflight,
            stop_reason=stop_reason,
        )

    if status == "completed":
        print(
            f"REPLACEMENT RUN COMPLETE: output={out_dir} samples={len(samples)} "
            f"plan_sha256={plan_sha256}"
        )
    else:
        print(
            f"REPLACEMENT RUN STOPPED: status={status} output={out_dir} "
            f"samples={len(samples)} reason={stop_reason}",
            file=sys.stderr,
        )
    return exit_code


# ---------------------------------------------------------------------------
# Self-tests (synthetic fixtures; no real benchmark data or binary)
# ---------------------------------------------------------------------------


def _selftest_manifest(tmp: Path, fake_bin: Path, mode: str, pairs: int, cap_s: float, schedule: list[str]) -> dict[str, Any]:
    input_path = tmp / f"input_{mode}_{pairs}.metta"
    input_path.write_text(mode + "\n", encoding="utf-8")
    bin_sha = _sha256(fake_bin)
    case = {
        "id": f"c_{mode}",
        "group": "selftest",
        "category": "selftest",
        "host_path": str(input_path),
        "container_path": str(input_path),
        "sha256": _sha256(input_path),
        "byte_len": input_path.stat().st_size,
        "auxiliary_inputs": [],
        "oracle_kind": "exact_scalar",
        "expected": {"values": ["42"]},
        "cap_s": cap_s,
        "kill_grace_s": 0.25,
        "cpu_affinity": [0],
        "pairs": pairs,
        "order_schedule": schedule,
        "commands": {
            "vm": [str(fake_bin), str(input_path)],
            "wam": [str(fake_bin), "--wam", str(input_path)],
        },
    }
    return {
        "protocol_version": "selftest",
        "manifest_seed": 1,
        "schedule_seed": 2,
        "main_pairs": pairs,
        "diag_pairs": 3,
        "warmup_policy": "per_case",
        "per_case_warmup_pairs": 1,
        "cpu_affinity": [0],
        "kill_grace_s": 0.25,
        "pins": {
            "release_binary_container": str(fake_bin),
            "release_binary_host": str(fake_bin),
            "release_binary_sha256": bin_sha,
            "cpu_affinity": [0],
            "kill_grace_s": 0.25,
        },
        "cases": [case],
    }


def run_self_test() -> int:
    """Exercise quiet preflight, no-overwrite, balanced schedules, hashes, and timeout preservation."""
    import tempfile

    import replacement_plan

    results: list[tuple[str, bool, str]] = []

    def check(name: str, cond: bool, note: str) -> None:
        results.append((name, bool(cond), note))

    with tempfile.TemporaryDirectory(prefix="bench63_repl_runner_selftest_") as td:
        tmp = Path(td)
        fake_bin = tmp / "fake_mork.py"
        fake_bin.write_text(
            "#!/usr/bin/env python3\n"
            "import sys, time\n"
            "args = sys.argv[1:]\n"
            "wam = '--wam' in args\n"
            "inp = [a for a in args if a != '--wam'][0]\n"
            "mode = open(inp).read().strip()\n"
            "if mode == 'sleep':\n"
            "    time.sleep(60)\n"
            "elif mode == 'ok':\n"
            "    print('[42]' if wam else '42')\n"
            "else:\n"
            "    raise SystemExit(9)\n",
            encoding="utf-8",
        )
        fake_bin.chmod(0o755)

        # 1. Quiet preflight helper.
        low = preflight_quiet(lambda: (0.4, 0.5, 0.6), threshold=2.0)
        high = preflight_quiet(lambda: (2.0, 1.0, 1.0), threshold=2.0)
        check("quiet_preflight_accepts_low", low["quiet"] is True, f"low={low}")
        check("quiet_preflight_rejects_equal_threshold", high["quiet"] is False, f"high={high}")

        # 2. Exclusive output directory never overwrites.
        out_existing = tmp / "existing"
        out_existing.mkdir()
        try:
            create_output_dir(out_existing)
            overwrite_rejected = False
        except FileExistsError:
            overwrite_rejected = True
        check("output_dir_no_overwrite", overwrite_rejected, "existing output dir was reused")

        # 3. Timeout fixture: one flagged 2-pair case whose samples never finish.
        manifest = _selftest_manifest(tmp, fake_bin, "sleep", 2, 0.2, ["vm-first", "wam-first"])
        manifest_path = tmp / "manifest.json"
        manifest_path.write_text(json.dumps(manifest), encoding="utf-8")
        records = [
            {
                "case_id": "c_sleep",
                "pair": 1,
                "backend": "vm",
                "loadavg_1m_pre": 2.5,
                "verdict": "TIMEOUT",
                "ok": False,
                "timed_out": True,
                "wall_s": 0.2,
                "cpu_s": 0.1,
                "is_warmup": False,
                "sample_kind": "measured",
            }
        ]
        results_path = tmp / "results.jsonl"
        results_path.write_text(json.dumps(records[0]) + "\n", encoding="utf-8")
        plan = replacement_plan.build_plan(
            manifest,
            records,
            manifest_path=manifest_path,
            results_path=results_path,
            run_metadata={"run_status": "completed"},
        )
        plan_path = tmp / "plan.json"
        plan_sha = replacement_plan.write_plan_exclusive(plan, plan_path)
        check(
            "runner_plan_has_balanced_block",
            plan["cases"][0]["blocks"][0]["block_balance"]["balanced"] is True,
            f"balance={plan['cases'][0]['blocks'][0]['block_balance']}",
        )

        out_ok = tmp / "out_timeout"
        rc = execute_plan(
            plan,
            plan_path=plan_path,
            plan_sha256=plan_sha,
            output_dir=out_ok,
            cwd=tmp,
            loadavg_fn=lambda: (0.1, 0.1, 0.1),
        )
        recs = replacement_plan.load_jsonl(out_ok / "results.jsonl")
        measured = [r for r in recs if not r["is_warmup"]]
        warmups = [r for r in recs if r["is_warmup"]]
        check("replacement_run_completed", rc == 0, f"rc={rc}")
        check("one_warmup_per_backend", len(warmups) == 2, f"warmups={len(warmups)}")
        check(
            "timeout_preserved",
            len(measured) == 4 and all(r["timed_out"] is True and r["verdict"] == "TIMEOUT" for r in measured),
            f"measured={[(r['backend'], r['verdict']) for r in measured]}",
        )
        check(
            "raw_partial_outputs_preserved",
            all(Path(r["stdout_path"]).is_file() and Path(r["stderr_path"]).is_file() for r in recs),
            "raw stdout/stderr missing",
        )
        check(
            "explicit_replacement_identity",
            all("::" in r["replacement_id"] for r in measured)
            and {r["original_pair"] for r in measured} == {1, 2},
            f"ids={[r['replacement_id'] for r in measured]}",
        )
        final = json.loads((out_ok / "results.json").read_text(encoding="utf-8"))
        check("results_json_status_completed", final["status"] == "completed", f"status={final['status']}")
        check(
            "results_json_records_hashes_environment",
            bool(final["manifest_sha256"])
            and bool(final["plan_sha256"])
            and bool(final["binary_sha256"])
            and isinstance(final.get("environment"), dict),
            "missing pinned hashes/environment",
        )

        # 4. Unquiet preflight stops cleanly with unfinished plan preserved and no samples.
        out_stop = tmp / "out_stop"
        rc_stop = execute_plan(
            plan,
            plan_path=plan_path,
            plan_sha256=plan_sha,
            output_dir=out_stop,
            cwd=tmp,
            loadavg_fn=lambda: (2.0, 1.0, 1.0),
        )
        stop_recs = replacement_plan.load_jsonl(out_stop / "results.jsonl")
        progress = json.loads((out_stop / "plan_progress.json").read_text(encoding="utf-8"))
        check("unquiet_returns_distinct_code", rc_stop == EXIT_PREFLIGHT_UNQUIET, f"rc={rc_stop}")
        check("unquiet_ran_no_samples", stop_recs == [], f"records={len(stop_recs)}")
        check(
            "unquiet_preserves_unfinished_plan",
            progress["status"] == "stopped_unquiet_preflight"
            and "c_sleep" in progress["pending_case_ids"]
            and (out_stop / "replacement_plan.json").is_file(),
            f"progress={progress['status']} pending={progress['pending_case_ids']}",
        )

        # 5. Schedule validation rejects an unbalanced plan.
        bad_plan = json.loads(json.dumps(plan))
        bad_case = bad_plan["cases"][0]
        bad_case["blocks"][0]["block_balance"]["order_modes"] = ["vm-first", "vm-first"]
        bad_case["blocks"][0]["block_balance"]["balanced"] = False
        try:
            validate_plan_schedule(bad_plan)
            unbalanced_rejected = False
        except ValueError:
            unbalanced_rejected = True
        check("unbalanced_schedule_rejected", unbalanced_rejected, "unbalanced plan accepted")

        # 6. Pinned input hash mismatch is rejected before output creation.
        original_manifest_text = manifest_path.read_text(encoding="utf-8")
        manifest_path.write_text(original_manifest_text + "\n", encoding="utf-8")
        try:
            verify_plan_inputs(plan)
            hash_mismatch_rejected = False
        except ValueError:
            hash_mismatch_rejected = True
        check("input_hash_mismatch_rejected", hash_mismatch_rejected, "tampered manifest accepted")
        manifest_path.write_text(original_manifest_text, encoding="utf-8")

    passed = sum(1 for _, ok, _ in results if ok)
    for name, ok, note in results:
        print(f"{'PASS' if ok else 'FAIL'}\t{name}" + ("" if ok else f"\t{note}"))
    print(f"\n{passed}/{len(results)} replacement runner self-tests passed")
    return 0 if passed == len(results) else 1


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Execute a PROTOCOL.md 3.4 replacement plan in a new exclusive directory."
    )
    parser.add_argument("--plan", help="Replacement plan JSON from replacement_plan.py")
    parser.add_argument("--output", help="New exclusive output directory")
    parser.add_argument("--plan-sha256", help="Optional expected plan SHA-256 pin")
    parser.add_argument(
        "--cwd",
        default="/repo",
        help="Working directory for child invocations (default: /repo, matching primary run)",
    )
    parser.add_argument(
        "--quiet-threshold",
        type=float,
        help="Override preflight 1-minute load-average threshold (default: plan value, 2.0)",
    )
    parser.add_argument("--dry-run", action="store_true", help="Validate pins and plan only")
    parser.add_argument("--self-test", action="store_true", help="Run synthetic self-tests")
    args = parser.parse_args(argv)

    if args.self_test:
        return run_self_test()
    if not args.plan or not args.output:
        parser.error("--plan and --output are required unless --self-test is used")

    try:
        plan, plan_sha = load_plan(Path(args.plan), args.plan_sha256)
        return execute_plan(
            plan,
            plan_path=Path(args.plan),
            plan_sha256=plan_sha,
            output_dir=Path(args.output),
            cwd=Path(args.cwd),
            quiet_threshold=args.quiet_threshold,
            dry_run=args.dry_run,
        )
    except (OSError, ValueError, KeyError, json.JSONDecodeError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return EXIT_VALIDATION


if __name__ == "__main__":
    raise SystemExit(main())
