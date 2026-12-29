#!/usr/bin/env python3
"""Isolated long-probe phase collection (artifact-only, long-probes only).

Consumes long-probes manifest/oracle, runs balanced plain/instrumented pairs,
validates answers strictly per oracle, extracts phase markers with the audited
phase collector, and writes raw/provenance/report artifacts to a unique out dir.

Does not run benchmarks by itself unless invoked. Default timeout cap is 120s.
"""
from __future__ import annotations

import argparse
import hashlib
import importlib.util
import json
import os
import selectors
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

SCHEMA_REPORT = "wam.long_probe_phase_report.v1"
SCHEMA_PROVENANCE = "wam.long_probe_phase_provenance.v1"
GIT_REV = "eec065fe5f473517fd6dd8c9466b2ebdcd11fac1"
DEFAULT_IMAGE_REF = "localhost/mork-parity@sha256:794a6fce4f471efeafdfa5a1408b145f628fa1d5ad00b84b1b9c7c7027d9487f"
BACKENDS = ["vm", "wam"]


def utc_now():
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def utc_stamp():
    return datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")


def sha256_bytes(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def ensure_dir(p: Path):
    p.mkdir(parents=True, exist_ok=True)


def write_json(path: Path, obj):
    path.write_text(json.dumps(obj, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def read_json(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))


def phase_matrix_script_path() -> Path:
    return Path(__file__).resolve().parents[1] / "scripts" / "run_phase_matrix.py"


def process_outcome_script_path() -> Path:
    return Path(__file__).resolve().parents[1] / "scripts" / "process_outcome.py"


def load_phase_matrix_module():
    """Load audited phase collector/validator from sibling scripts dir."""
    script = phase_matrix_script_path()
    spec = importlib.util.spec_from_file_location("run_phase_matrix_audited", script)
    if spec is None or spec.loader is None:
        raise RuntimeError(f"cannot load audited phase collector: {script}")
    mod = importlib.util.module_from_spec(spec)
    # Avoid clobbering an existing unrelated module name.
    sys.modules[spec.name] = mod
    spec.loader.exec_module(mod)
    return mod


def load_process_outcome_module():
    """Load shared process outcome classifier from sibling scripts dir."""
    script = process_outcome_script_path()
    spec = importlib.util.spec_from_file_location("process_outcome_shared", script)
    if spec is None or spec.loader is None:
        raise RuntimeError(f"cannot load process outcome classifier: {script}")
    mod = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = mod
    spec.loader.exec_module(mod)
    return mod


def _split_lines_preserve_last_empty(stdout_bytes: bytes):
    # Normalize line endings to LF for semantic parsing only; raw bytes are saved separately.
    text = stdout_bytes.decode("utf-8", errors="replace")
    # Remove exactly one trailing newline (LF/CRLF) if present, then split.
    if text.endswith("\r\n"):
        text = text[:-2]
    elif text.endswith("\n"):
        text = text[:-1]
    if text == "":
        return []
    return text.split("\n")


def normalize_inc_line(line: str, backend: str) -> str:
    if backend == "wam":
        if line.startswith("[") and line.endswith("]"):
            return line[1:-1]
        raise ValueError(f"wam inc line missing outer brackets: {line!r}")
    if backend == "vm":
        return line
    raise ValueError(f"unknown backend: {backend!r}")


def parse_inc_output(stdout_bytes: bytes, backend: str):
    lines = _split_lines_preserve_last_empty(stdout_bytes)
    tokens = []
    errors = []
    for i, line in enumerate(lines):
        try:
            tokens.append(normalize_inc_line(line, backend))
        except Exception as e:
            errors.append(f"line[{i}]:{e}")
            tokens.append(line)
    return tokens, errors


def _parse_paren_tokens(inner: str):
    inner = inner.strip()
    if inner == "":
        return []
    # Answers are integer tokens separated by spaces in these probes.
    return inner.split()


def normalize_collapse_line(line: str, backend: str):
    """Return (tokens, normalized_form, errors)."""
    errors = []
    raw = line
    if backend == "wam":
        if not (raw.startswith("[") and raw.endswith("]")):
            errors.append("wam collapse line missing outer brackets")
            inner = raw
        else:
            inner = raw[1:-1]
    elif backend == "vm":
        inner = raw
    else:
        return [], raw, [f"unknown backend:{backend!r}"]

    if not (inner.startswith("(") and inner.endswith(")")):
        errors.append("collapse payload missing outer parens")
        return [], inner, errors
    tokens = _parse_paren_tokens(inner[1:-1])
    return tokens, inner, errors


def parse_collapse_output(stdout_bytes: bytes, backend: str):
    lines = _split_lines_preserve_last_empty(stdout_bytes)
    if len(lines) == 0:
        return [], [], ["empty_stdout"]
    if len(lines) != 1:
        # Still parse first line for diagnostics but mark error.
        tokens, normalized, errors = normalize_collapse_line(lines[0], backend)
        errors = [f"expected_single_line_got_{len(lines)}"] + errors
        return tokens, lines, errors
    tokens, normalized, errors = normalize_collapse_line(lines[0], backend)
    return tokens, lines, errors


def _multiset(tokens):
    m = {}
    for t in tokens:
        m[t] = m.get(t, 0) + 1
    return m


def _duplicates(tokens):
    seen = set()
    dups = set()
    for t in tokens:
        if t in seen:
            dups.add(t)
        seen.add(t)
    return sorted(dups)


def validate_inc(case: dict, backend: str, stdout_bytes: bytes, exit_code, timed_out: bool) -> dict:
    expected = [str(x) for x in case["expected_answers_ordered"]]
    tokens, parse_errors = parse_inc_output(stdout_bytes, backend)
    dups = _duplicates(tokens)
    result = {
        "case": case["id"],
        "backend": backend,
        "kind": case["comparison"]["kind"],
        "exit_code": exit_code,
        "timed_out": bool(timed_out),
        "parse_errors": parse_errors,
        "line_count": len(tokens),
        "expected_count": len(expected),
        "count_match": len(tokens) == len(expected),
        "ordered_sequence_match": tokens == expected,
        "multiset_match": _multiset(tokens) == _multiset(expected),
        "no_duplicates_actual": len(dups) == 0,
        "duplicate_values": dups,
        "first_mismatch": None,
    }
    if tokens != expected:
        for i, (a, e) in enumerate(zip(tokens, expected)):
            if a != e:
                result["first_mismatch"] = {"index": i, "actual": a, "expected": e}
                break
        if result["first_mismatch"] is None:
            result["first_mismatch"] = {
                "index": min(len(tokens), len(expected)),
                "actual": tokens[min(len(tokens), len(expected))] if len(tokens) > len(expected) else "<missing>",
                "expected": expected[min(len(tokens), len(expected))] if len(expected) > len(tokens) else "<extra>",
            }
    result["oracle_pass"] = (
        exit_code == 0
        and not timed_out
        and not parse_errors
        and result["count_match"]
        and result["ordered_sequence_match"]
        and result["multiset_match"]
        and result["no_duplicates_actual"]
    )
    return result


def validate_collapse(case: dict, backend: str, stdout_bytes: bytes, exit_code, timed_out: bool) -> dict:
    expected = [str(x) for x in case.get("expected_answers_canonical", case.get("expected_multiset_sorted", []))]
    # expected_multiset_sorted is authoritative for multiset; canonical gives display order.
    expected_multiset = [str(x) for x in case.get("expected_multiset_sorted", expected)]
    tokens, lines, parse_errors = parse_collapse_output(stdout_bytes, backend)
    dups = _duplicates(tokens)
    actual_multiset = sorted(tokens)
    expected_multiset_sorted = sorted(expected_multiset)
    result = {
        "case": case["id"],
        "backend": backend,
        "kind": case["comparison"]["kind"],
        "exit_code": exit_code,
        "timed_out": bool(timed_out),
        "parse_errors": parse_errors,
        "line_count": len(lines),
        "answer_count": len(tokens),
        "expected_count": len(expected_multiset),
        "count_match": len(tokens) == len(expected_multiset),
        "multiset_match": actual_multiset == expected_multiset_sorted,
        "no_duplicates_actual": len(dups) == 0,
        "duplicate_values": dups,
        "order_match_informational": tokens == expected,
        "parsed_as_empty_collapse": len(tokens) == 0 and len(parse_errors) == 0 and len(lines) == 1,
    }
    # Strict semantic pass per oracle: no timeout, exit 0, count+multiset+no-dup.
    # Also require parseable single-line collapse (no parse errors).
    result["oracle_pass"] = (
        exit_code == 0
        and not timed_out
        and not parse_errors
        and result["count_match"]
        and result["multiset_match"]
        and result["no_duplicates_actual"]
    )
    # For explicit empty-collapse case, require parsed_as_empty_collapse.
    if case.get("expected_count", None) == 0:
        result["oracle_pass"] = result["oracle_pass"] and result["parsed_as_empty_collapse"]
    return result


def validate_case(case: dict, backend: str, stdout_bytes: bytes, exit_code, timed_out: bool) -> dict:
    kind = case["comparison"]["kind"]
    if kind == "per_line_ordered_sequence":
        return validate_inc(case, backend, stdout_bytes, exit_code, timed_out)
    if kind == "collapse_multiset":
        return validate_collapse(case, backend, stdout_bytes, exit_code, timed_out)
    return {
        "case": case.get("id"),
        "backend": backend,
        "kind": kind,
        "exit_code": exit_code,
        "timed_out": bool(timed_out),
        "parse_errors": [f"unknown_comparison_kind:{kind}"],
        "oracle_pass": False,
    }


def compare_plain_instrumented(
    case: dict,
    backend: str,
    plain_validation: dict,
    instr_validation: dict,
    plain_nonphase_stderr_sha256: str | None = None,
    instrumented_nonphase_stderr_sha256: str | None = None,
) -> dict:
    """Compare plain/instrumented results per backend.

    Semantic oracle remains authoritative for answer correctness (including
    order-insensitive collapse multiset cases). Additionally, exact nonphase
    stderr bytes (hash) must match per pair when provided.
    """
    kind = case["comparison"]["kind"]
    same_semantic = False
    detail = {}
    if kind == "per_line_ordered_sequence":
        same_semantic = (
            plain_validation.get("ordered_sequence_match") is True
            and instr_validation.get("ordered_sequence_match") is True
            and plain_validation.get("oracle_pass") is True
            and instr_validation.get("oracle_pass") is True
        )
        detail["requirement"] = "both plain and instrumented pass strict ordered oracle for same backend"
    elif kind == "collapse_multiset":
        same_semantic = (
            plain_validation.get("multiset_match") is True
            and instr_validation.get("multiset_match") is True
            and plain_validation.get("count_match") is True
            and instr_validation.get("count_match") is True
            and plain_validation.get("no_duplicates_actual") is True
            and instr_validation.get("no_duplicates_actual") is True
            and plain_validation.get("oracle_pass") is True
            and instr_validation.get("oracle_pass") is True
        )
        detail["requirement"] = "both plain and instrumented pass strict multiset/count/no-dup oracle for same backend"
        detail["plain_order_informational"] = plain_validation.get("order_match_informational")
        detail["instrumented_order_informational"] = instr_validation.get("order_match_informational")
    else:
        detail["requirement"] = "unknown kind"

    nonphase_stderr_match = None
    if plain_nonphase_stderr_sha256 is not None or instrumented_nonphase_stderr_sha256 is not None:
        nonphase_stderr_match = plain_nonphase_stderr_sha256 == instrumented_nonphase_stderr_sha256
        detail["nonphase_stderr_match"] = nonphase_stderr_match
        detail["plain_nonphase_stderr_sha256"] = plain_nonphase_stderr_sha256
        detail["instrumented_nonphase_stderr_sha256"] = instrumented_nonphase_stderr_sha256

    ok = same_semantic and (nonphase_stderr_match is not False)
    return {
        "case": case["id"],
        "backend": backend,
        "kind": kind,
        "plain_oracle_pass": plain_validation.get("oracle_pass"),
        "instrumented_oracle_pass": instr_validation.get("oracle_pass"),
        "semantic_match": same_semantic,
        "nonphase_stderr_match": nonphase_stderr_match,
        "pass": ok,
        "detail": detail,
    }

def run_one(cmd, env, timeout_s, cwd=None):
    started_wall = time.monotonic_ns()
    started_utc = utc_now()
    proc = subprocess.Popen(
        cmd,
        cwd=cwd,
        env=env,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
    )
    sel = selectors.DefaultSelector()
    try:
        sel.register(proc.stdout, selectors.EVENT_READ)
        sel.register(proc.stderr, selectors.EVENT_READ)
        out_chunks = []
        err_chunks = []
        timed_out = False
        deadline = time.monotonic() + timeout_s
        while True:
            if not timed_out and time.monotonic() >= deadline:
                timed_out = True
                try:
                    proc.kill()
                except OSError:
                    pass
            events = sel.select(timeout=0.05)
            for key, _ in events:
                chunk = os.read(key.fileobj.fileno(), 65536)
                if not chunk:
                    continue
                if key.fileobj is proc.stdout:
                    out_chunks.append(chunk)
                else:
                    err_chunks.append(chunk)
            if proc.poll() is not None:
                # drain
                while True:
                    events = sel.select(timeout=0)
                    if not events:
                        break
                    did = False
                    for key, _ in events:
                        chunk = os.read(key.fileobj.fileno(), 65536)
                        if chunk:
                            did = True
                            if key.fileobj is proc.stdout:
                                out_chunks.append(chunk)
                            else:
                                err_chunks.append(chunk)
                    if not did:
                        break
                break
    finally:
        try:
            sel.close()
        except Exception:
            pass
    try:
        proc.wait(timeout=5)
    except subprocess.TimeoutExpired:
        proc.kill()
        proc.wait(timeout=5)
    ended_wall = time.monotonic_ns()
    ended_utc = utc_now()
    # Close child pipes to avoid ResourceWarning / leaks.
    try:
        if proc.stdout is not None:
            proc.stdout.close()
    except Exception:
        pass
    try:
        if proc.stderr is not None:
            proc.stderr.close()
    except Exception:
        pass
    stdout_b = b"".join(out_chunks)
    stderr_b = b"".join(err_chunks)
    return {
        "stdout": stdout_b,
        "stderr": stderr_b,
        "exit_code": proc.returncode,
        "timed_out": timed_out,
        "wall_ns": ended_wall - started_wall,
        "started_utc": started_utc,
        "ended_utc": ended_utc,
    }


def make_env(phase_profile: bool):
    env = os.environ.copy()
    if phase_profile:
        env["MORK_PHASE_PROFILE"] = "1"
    else:
        env.pop("MORK_PHASE_PROFILE", None)
    return env


def collect_phase(phase_mod, stderr_bytes: bytes, wall_ns: int):
    markers, nonphase = phase_mod.extract_phase_markers(stderr_bytes)
    record = {
        "marker_count": len(markers),
        "phase_profile_present": len(markers) > 0,
        "phase_valid": False,
        "phase_errors": [],
        "phase_sum_ns": None,
        "phases": None,
        "markers": [],
    }
    if len(markers) == 0:
        record["phase_errors"] = ["missing_phase_marker"]
        record["nonphase_stderr_sha256"] = sha256_bytes(nonphase)
        return record
    # Validate all markers; require exactly one valid marker for a clean record.
    all_errors = []
    valid = []
    for idx, m in enumerate(markers):
        entry = {"index": idx, "parse_error": m.get("parse_error")}
        obj = m.get("json")
        if m.get("parse_error"):
            all_errors.append(f"marker[{idx}]:{m['parse_error']}")
            entry["valid"] = False
            entry["errors"] = [m["parse_error"]]
            record["markers"].append(entry)
            continue
        ok, errors, phase_sum = phase_mod.validate_phase_marker(obj, process_wall_ns=wall_ns)
        entry["valid"] = ok
        entry["errors"] = errors
        entry["phase_sum_ns"] = phase_sum
        record["markers"].append(entry)
        if ok:
            valid.append((obj, phase_sum))
        else:
            all_errors.extend([f"marker[{idx}]:{e}" for e in errors])
    if len(markers) != 1:
        all_errors.append(f"expected_exactly_one_phase_marker_got_{len(markers)}")
    if len(valid) == 1 and len(markers) == 1:
        record["phase_valid"] = True
        record["phases"] = valid[0][0].get("phases")
        record["phase_sum_ns"] = valid[0][1]
        record["schema"] = valid[0][0].get("schema")
        record["kind"] = valid[0][0].get("kind")
    else:
        # If there is exactly one marker and it's valid, handled above; otherwise invalid.
        if len(valid) == 1 and len(markers) != 1:
            # keep phases for diagnosis but mark invalid
            record["phases"] = valid[0][0].get("phases")
            record["phase_sum_ns"] = valid[0][1]
        record["phase_valid"] = False
    record["phase_errors"] = all_errors
    record["nonphase_stderr_sha256"] = sha256_bytes(nonphase)
    record["nonphase_stderr_len"] = len(nonphase)
    return record


def build_provenance(args, manifest, oracle, plain_bin, inst_bin, cases, phase_collector_path: Path | None = None):
    def bin_meta(path: Path):
        st = path.stat() if path.exists() else None
        return {
            "path": str(path),
            "exists": path.exists(),
            "size": st.st_size if st else None,
            "sha256": sha256_file(path) if path.exists() else None,
        }
    phase_collector = None
    if phase_collector_path is not None:
        phase_collector = {
            "path": str(phase_collector_path),
            "sha256": sha256_file(phase_collector_path) if phase_collector_path.exists() else None,
        }
    return {
        "schema": SCHEMA_PROVENANCE,
        "generated_utc": utc_now(),
        "git_rev_pinned": GIT_REV,
        "script": str(Path(__file__).resolve()),
        "script_sha256": sha256_file(Path(__file__).resolve()),
        "manifest_path": str(args.manifest),
        "manifest_sha256": sha256_file(Path(args.manifest)),
        "manifest_schema": manifest.get("schema"),
        "oracle_path": str(args.oracle),
        "oracle_sha256": sha256_file(Path(args.oracle)),
        "oracle_schema": oracle.get("schema"),
        "phase_collector_path": phase_collector["path"] if phase_collector else None,
        "phase_collector_sha256": phase_collector["sha256"] if phase_collector else None,
        "plain_bin": bin_meta(plain_bin),
        "instrumented_bin": bin_meta(inst_bin),
        "execution_mode": args.execution_mode,
        "image_ref": args.image_ref if args.execution_mode == "container" else None,
        "image_ref_recorded": args.image_ref,
        "taskset_cpu": args.taskset_cpu,
        "timeout_cap_s": args.timeout_cap,
        "warmups": args.warmups,
        "iterations": args.iterations,
        "backends": list(BACKENDS),
        "cases": [c["id"] for c in cases],
        "hostname": os.uname().nodename,
        "uname": " ".join(os.uname()),
        "python": sys.version,
    }

def resolve_input_path(case: dict, args) -> Path:
    input_path = Path(args.inputs_dir) / Path(case["input_file"]).name
    # manifest stores "inputs/..." but inputs_dir is the inputs dir; handle both
    if not input_path.exists():
        alt = Path(args.root) / ".scratch" / "wam-component-profiling" / "phase-instrumentation" / "long-probes" / case["input_file"]
        if alt.exists():
            input_path = alt
        else:
            # try as relative to manifest dir
            input_path = Path(args.manifest).resolve().parent / case["input_file"]
    return input_path


def verify_inputs_and_oracle(manifest: dict, oracle: dict, args) -> list[str]:
    errors: list[str] = []
    # Validate expected schema constants early (reject tampered/mismatched schema files).
    expected_manifest_schema = "wam.phase_long_probes.manifest.v1"
    expected_oracle_schema = "wam.phase_long_probes.oracle.v1"
    manifest_schema = manifest.get("schema")
    if manifest_schema != expected_manifest_schema:
        errors.append(
            f"manifest schema mismatch: expected={expected_manifest_schema!r} got={manifest_schema!r}"
        )
    oracle_schema = oracle.get("schema")
    if oracle_schema != expected_oracle_schema:
        errors.append(
            f"oracle schema mismatch: expected={expected_oracle_schema!r} got={oracle_schema!r}"
        )
    manifest_cases = {c["id"]: c for c in manifest.get("cases", [])}
    oracle_cases = {c["id"]: c for c in oracle.get("cases", [])}
    case_ids = [c["id"] for c in manifest.get("cases", [])]
    for cid in case_ids:
        mc = manifest_cases.get(cid)
        oc = oracle_cases.get(cid)
        if mc is None:
            errors.append(f"{cid}: missing manifest case")
            continue
        if oc is None:
            errors.append(f"{cid}: missing oracle case")
            continue
        # Oracle must agree with manifest on shared fields.
        for field in ("expected_count", "input_file"):
            mv = mc.get(field)
            ov = oc.get(field)
            if ov is not None and mv != ov:
                errors.append(f"{cid}: manifest/oracle mismatch for {field}: manifest={mv!r} oracle={ov!r}")
        # If oracle carries hash fields, they must match manifest hashes.
        for field in ("expected_multiset_sha256", "expected_ordered_sha256", "input_sha256"):
            mv = mc.get(field)
            ov = oc.get(field)
            if ov is not None and mv != ov:
                errors.append(f"{cid}: manifest/oracle mismatch for {field}: manifest={mv!r} oracle={ov!r}")
        # Verify expected arrays against manifest SHA256 using exact generator canonical encoding.
        # Canonical: json.dumps(..., ensure_ascii=False) with default separators (',', ':')
        expected_ordered = oc.get("expected_answers_ordered")
        if expected_ordered is None:
            errors.append(f"{cid}: oracle missing expected_answers_ordered")
        else:
            actual_ord_sha = sha256_bytes(json.dumps(expected_ordered, ensure_ascii=False).encode("utf-8"))
            expected_ord_sha = mc.get("expected_ordered_sha256")
            if expected_ord_sha is not None and actual_ord_sha != expected_ord_sha:
                errors.append(
                    f"{cid}: expected_ordered_sha256 mismatch (canonical json): expected={expected_ord_sha} actual={actual_ord_sha}"
                )
        expected_multiset = oc.get("expected_multiset_sorted")
        if expected_multiset is None:
            # Some cases may not store it explicitly; fall back to ordered list if present.
            expected_multiset = oc.get("expected_answers_ordered")
        if expected_multiset is None:
            errors.append(f"{cid}: oracle missing expected_multiset_sorted/expected_answers_ordered")
        else:
            actual_ms_sha = sha256_bytes(json.dumps(expected_multiset, ensure_ascii=False).encode("utf-8"))
            expected_ms_sha = mc.get("expected_multiset_sha256")
            if expected_ms_sha is not None and actual_ms_sha != expected_ms_sha:
                errors.append(
                    f"{cid}: expected_multiset_sha256 mismatch (canonical json): expected={expected_ms_sha} actual={actual_ms_sha}"
                )
        # Input bytes must match manifest hash before execution.
        input_path = resolve_input_path({**oc, "manifest": mc}, args)
        if not input_path.exists():
            errors.append(f"{cid}: input missing: {input_path}")
            continue
        actual_sha = sha256_file(input_path)
        expected_sha = mc.get("input_sha256")
        if expected_sha is not None and actual_sha != expected_sha:
            errors.append(
                f"{cid}: input sha256 mismatch: expected={expected_sha} actual={actual_sha} path={input_path}"
            )
        actual_bytes = input_path.stat().st_size
        expected_bytes = mc.get("input_bytes")
        if expected_bytes is not None and actual_bytes != expected_bytes:
            errors.append(
                f"{cid}: input bytes mismatch: expected={expected_bytes} actual={actual_bytes} path={input_path}"
            )
    return errors


def run_case_backend(phase_mod, args, case, backend, out_raw, iteration, warmup, outcome_mod=None):
    input_path = resolve_input_path(case, args)
    if not input_path.exists():
        raise FileNotFoundError(f"input not found for {case['id']}: {input_path}")

    results = {}
    for mode, binary, phase_profile in (
        ("plain", Path(args.plain_bin), False),
        ("instrumented", Path(args.instrumented_bin), True),
    ):
        cmd_prefix = []
        if args.taskset_cpu:
            cmd_prefix = ["taskset", "-c", str(args.taskset_cpu)]
        # Pinned CLI (src/main.rs): mork-metta [--wam] <file.metta>
        cmd = cmd_prefix + [str(binary)]
        if backend == "wam":
            cmd.append("--wam")
        elif backend != "vm":
            raise ValueError(f"unknown backend: {backend!r}")
        cmd.append(str(input_path))
        env = make_env(phase_profile)
        proc = run_one(cmd, env=env, timeout_s=args.timeout_cap, cwd=args.root)

        base = f"{'warmup' if warmup else 'meas'}-it{iteration}-{mode}-{backend}-{case['id']}"
        stdout_path = out_raw / "stdout" / f"{base}.out"
        stderr_path = out_raw / "stderr" / f"{base}.err"
        stdout_path.write_bytes(proc["stdout"])
        stderr_path.write_bytes(proc["stderr"])

        validation = validate_case(case, backend, proc["stdout"], proc["exit_code"], proc["timed_out"])
        validation["mode"] = mode
        validation["iteration"] = iteration
        validation["warmup"] = warmup
        validation["stdout_path"] = str(stdout_path)
        validation["stderr_path"] = str(stderr_path)
        validation["stdout_sha256"] = sha256_bytes(proc["stdout"])
        validation["stderr_sha256"] = sha256_bytes(proc["stderr"])
        validation["wall_ns"] = proc["wall_ns"]

        markers, nonphase_stderr = phase_mod.extract_phase_markers(proc["stderr"])
        nonphase_stderr_sha256 = sha256_bytes(nonphase_stderr)
        outcome = None
        if outcome_mod is not None:
            outcome = outcome_mod.classify_process_outcome(proc["exit_code"], proc["timed_out"], proc["stderr"])
            outcome["stderr_sha256"] = sha256_bytes(proc["stderr"])
            validation["outcome"] = outcome

        phase_record = None
        if phase_profile:
            phase_record = collect_phase(phase_mod, proc["stderr"], proc["wall_ns"])
            phase_record["case"] = case["id"]
            phase_record["backend"] = backend
            phase_record["mode"] = mode
            phase_record["iteration"] = iteration
            phase_record["warmup"] = warmup
            phase_record["oracle_pass"] = validation["oracle_pass"]
            phase_record["stdout_sha256"] = validation["stdout_sha256"]
            phase_record["nonphase_stderr_sha256"] = nonphase_stderr_sha256
            if outcome is not None:
                phase_record["outcome"] = outcome
            phase_json_path = out_raw / "phases" / f"{base}.json"
            write_json(phase_json_path, phase_record)
            phase_record["phase_json_path"] = str(phase_json_path)

        sample = {
            "schema": "wam.long_probe_process_sample.v1",
            "case": case["id"],
            "backend": backend,
            "mode": mode,
            "iteration": iteration,
            "warmup": warmup,
            "cmd": cmd,
            "exit_code": proc["exit_code"],
            "timed_out": proc["timed_out"],
            "wall_ns": proc["wall_ns"],
            "started_utc": proc["started_utc"],
            "ended_utc": proc["ended_utc"],
            "stdout_path": str(stdout_path),
            "stderr_path": str(stderr_path),
            "stdout_sha256": validation["stdout_sha256"],
            "stderr_sha256": validation["stderr_sha256"],
            "nonphase_stderr_sha256": nonphase_stderr_sha256,
            "oracle_pass": validation["oracle_pass"],
            "validation": validation,
            "phase": phase_record,
        }
        if outcome is not None:
            sample["outcome"] = outcome
        results[mode] = sample
    return results


def _outcome_for_sample(sample: dict) -> dict:
    outcome = sample.get("outcome")
    if isinstance(outcome, dict) and outcome.get("kind"):
        return outcome
    # Backward-compatible fallback for samples without explicit outcome.
    v = sample.get("validation") or {}
    exit_code = v.get("exit_code", sample.get("exit_code"))
    timed_out = bool(v.get("timed_out", sample.get("timed_out")))
    stderr_text = ""
    try:
        stderr_path = v.get("stderr_path")
        if stderr_path:
            stderr_text = Path(stderr_path).read_text(errors="replace")
    except Exception:
        stderr_text = ""
    low = stderr_text.lower()
    subclass = None
    if "stack overflow" in low or "has overflowed its stack" in low:
        subclass = "rust_stack_overflow"
    elif "sigabrt" in low:
        subclass = "sigabrt"
    elif "panicked at" in low:
        subclass = "panic_abort"
    elif "fatal runtime error" in low:
        subclass = "fatal_runtime_error"

    if timed_out:
        kind = "timeout"
    elif isinstance(exit_code, int) and exit_code < 0:
        kind = "process_abort"
        if subclass is None:
            sig = -exit_code
            subclass = "sigabrt" if sig == 6 else ("sigsegv" if sig == 11 else f"signal_{sig}")
    elif exit_code == 0:
        kind = "ok"
        subclass = None
    else:
        # Positive nonzero without signal evidence: command failure.
        # Stderr subclass is diagnostic only.
        kind = "command_failure"
    return {"kind": kind, "exit_code": exit_code, "timed_out": timed_out, "stderr_subclass": subclass}


def aggregate_report(manifest, oracle, samples, comparisons, provenance):
    measured = [s for s in samples if not s.get("warmup")]
    phase_samples = [s for s in measured if s.get("mode") == "instrumented"]
    failures = []

    # Group samples by pair to emit process-level failures once per pair when appropriate.
    pair_samples = {}
    for s in samples:
        k = (bool(s.get("warmup")), s["case"], s["backend"], s["iteration"])
        pair_samples.setdefault(k, []).append(s)

    pair_outcome_kind = {}
    for k, members in pair_samples.items():
        outcomes = [_outcome_for_sample(s) for s in members]
        kinds = [o.get("kind", "ok") for o in outcomes]
        # Pair-level classification: if any abort, pair is process_abort; else timeout; else command_failure; else ok.
        if any(knd == "process_abort" for knd in kinds):
            pair_kind = "process_abort"
        elif any(knd == "timeout" for knd in kinds):
            pair_kind = "timeout"
        elif any(knd == "command_failure" for knd in kinds):
            pair_kind = "command_failure"
        else:
            pair_kind = "ok"
        pair_outcome_kind[k] = pair_kind

        non_ok = [(s, o) for s, o in zip(members, outcomes) if o.get("kind") != "ok"]
        if not non_ok:
            continue

        # Emit a single pair-level failure when all members share the same non-ok outcome kind.
        unique_kinds = sorted({o.get("kind") for _, o in non_ok})
        if len(unique_kinds) == 1 and len(members) > 1:
            kind = unique_kinds[0]
            rep_s, rep_o = non_ok[0]
            f = {
                "kind": kind,
                "case": rep_s["case"],
                "backend": rep_s["backend"],
                "iteration": rep_s["iteration"],
                "warmup": bool(rep_s.get("warmup")),
                "modes": sorted(s.get("mode") for s, _ in non_ok),
                "exit_codes": {s.get("mode"): o.get("exit_code") for s, o in non_ok},
                "timed_out": any(bool(o.get("timed_out")) for _, o in non_ok),
            }
            subclasses = {s.get("mode"): o.get("stderr_subclass") for s, o in non_ok if o.get("stderr_subclass")}
            if subclasses:
                unique = {v for v in subclasses.values() if v is not None}
                f["stderr_subclass"] = next(iter(unique)) if len(unique) == 1 else subclasses
            stderr_shas = {s.get("mode"): (o.get("stderr_sha256") or (s.get("validation") or {}).get("stderr_sha256")) for s, o in non_ok}
            stderr_shas = {m: v for m, v in stderr_shas.items() if v}
            if stderr_shas:
                unique = {v for v in stderr_shas.values()}
                f["stderr_sha256"] = next(iter(unique)) if len(unique) == 1 else stderr_shas
            failures.append(f)
        else:
            # Mixed or single-mode non-ok outcomes: report per sample for diagnostics.
            for s, o in non_ok:
                f = {
                    "kind": o.get("kind", "command_failure"),
                    "case": s["case"],
                    "backend": s["backend"],
                    "mode": s.get("mode"),
                    "iteration": s["iteration"],
                    "warmup": bool(s.get("warmup")),
                    "exit_code": o.get("exit_code"),
                    "timed_out": bool(o.get("timed_out")),
                }
                if o.get("stderr_subclass"):
                    f["stderr_subclass"] = o.get("stderr_subclass")
                stderr_sha = o.get("stderr_sha256") or (s.get("validation") or {}).get("stderr_sha256")
                if stderr_sha:
                    f["stderr_sha256"] = stderr_sha
                failures.append(f)

    # Gate oracle/phase validity only for process-ok samples.
    for s in samples:
        outcome = _outcome_for_sample(s)
        if outcome.get("kind") != "ok":
            continue
        if not s["validation"]["oracle_pass"]:
            failures.append({
                "kind": "oracle_failure",
                "case": s["case"], "backend": s["backend"], "mode": s["mode"], "iteration": s["iteration"],
                "warmup": bool(s.get("warmup")),
                "errors": s["validation"].get("parse_errors"),
                "count_match": s["validation"].get("count_match"),
                "multiset_match": s["validation"].get("multiset_match"),
                "ordered_sequence_match": s["validation"].get("ordered_sequence_match"),
                "no_duplicates_actual": s["validation"].get("no_duplicates_actual"),
                "timed_out": s["validation"].get("timed_out"),
                "exit_code": s["validation"].get("exit_code"),
            })
        if s.get("mode") == "instrumented":
            ph = s.get("phase") or {}
            if not ph.get("phase_profile_present"):
                failures.append({"kind": "missing_phase", "case": s["case"], "backend": s["backend"], "iteration": s["iteration"], "warmup": bool(s.get("warmup"))})
            elif not ph.get("phase_valid"):
                failures.append({"kind": "invalid_phase", "case": s["case"], "backend": s["backend"], "iteration": s["iteration"], "warmup": bool(s.get("warmup")), "errors": ph.get("phase_errors")})

    for c in comparisons:
        pair_key = (bool(c.get("warmup")), c["case"], c["backend"], c.get("iteration"))
        # Suppress secondary mismatch noise when the pair already has a process-level failure.
        if pair_outcome_kind.get(pair_key, "ok") != "ok":
            continue
        if not c["pass"]:
            failures.append({"kind": "plain_instrumented_mismatch", "case": c["case"], "backend": c["backend"], "iteration": c.get("iteration"), "warmup": bool(c.get("warmup")), "detail": c["detail"]})

    # balanced pairs check (all iterations including warmups)
    pair_keys = {}
    for s in samples:
        k = (s.get("warmup"), s["case"], s["backend"], s["iteration"])
        pair_keys.setdefault(k, set()).add(s["mode"])
    unbalanced = [{"warmup": bool(k[0]), "case": k[1], "backend": k[2], "iteration": k[3], "modes": sorted(v)} for k, v in sorted(pair_keys.items()) if v != {"plain", "instrumented"}]
    for u in unbalanced:
        failures.append({"kind": "unbalanced_pair", **u})

    return {
        "schema": SCHEMA_REPORT,
        "generated_utc": utc_now(),
        "provenance_schema": provenance.get("schema"),
        "ok": len(failures) == 0 and len(measured) > 0 and len(unbalanced) == 0,
        "measured_sample_count": len(measured),
        "measured_phase_sample_count": len(phase_samples),
        "comparison_count": len(comparisons),
        "unbalanced_pairs": unbalanced,
        "failures": failures,
        "comparisons": comparisons,
    }


def render_report_md(report: dict) -> str:
    lines = []
    lines.append("# Long-probe phase collection report")
    lines.append("")
    lines.append(f"- generated_utc: {report['generated_utc']}")
    lines.append(f"- ok: {report['ok']}")
    lines.append(f"- measured_sample_count: {report['measured_sample_count']}")
    lines.append(f"- measured_phase_sample_count: {report['measured_phase_sample_count']}")
    lines.append(f"- comparison_count: {report['comparison_count']}")
    lines.append(f"- failure_count: {len(report['failures'])}")
    lines.append("")
    if report["failures"]:
        lines.append("## Failures")
        for f in report["failures"]:
            lines.append(f"- {json.dumps(f, sort_keys=True)}")
        lines.append("")
    lines.append("## Comparisons")
    for c in report["comparisons"]:
        lines.append(f"- {c['case']} {c['backend']}: pass={c['pass']} plain_oracle={c['plain_oracle_pass']} instrumented_oracle={c['instrumented_oracle_pass']}")
    lines.append("")
    return "\n".join(lines)


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", default=os.getcwd())
    ap.add_argument("--plain-bin", required=True)
    ap.add_argument("--instrumented-bin", required=True)
    ap.add_argument("--manifest", default=None)
    ap.add_argument("--oracle", default=None)
    ap.add_argument("--inputs-dir", default=None)
    ap.add_argument("--out", default=None)
    ap.add_argument("--warmups", type=int, default=0)
    ap.add_argument("--iterations", type=int, default=1)
    ap.add_argument("--timeout-cap", type=float, default=120.0)
    ap.add_argument("--taskset-cpu", default="0")
    ap.add_argument("--execution-mode", default="host", choices=["host", "container", "unknown"])
    ap.add_argument("--image-ref", default=DEFAULT_IMAGE_REF)
    ap.add_argument("--cases", default="", help="Comma-separated case ids to run (default: all)")
    args = ap.parse_args(argv)

    if args.warmups < 0 or args.iterations < 1:
        print("error: warmups>=0 and iterations>=1 required", file=sys.stderr)
        return 2
    if args.timeout_cap <= 0:
        print("error: --timeout-cap must be > 0", file=sys.stderr)
        return 2

    base_dir = Path(__file__).resolve().parent
    args.manifest = Path(args.manifest) if args.manifest else base_dir / "manifest.json"
    args.oracle = Path(args.oracle) if args.oracle else base_dir / "oracle.json"
    args.inputs_dir = Path(args.inputs_dir) if args.inputs_dir else base_dir / "inputs"

    manifest = read_json(Path(args.manifest))
    oracle = read_json(Path(args.oracle))
    cases = list(oracle.get("cases", []))
    manifest_cases = {c["id"]: c for c in manifest.get("cases", [])}
    # Ensure manifest and oracle agree on case ids.
    oracle_ids = [c["id"] for c in cases]
    manifest_ids = [c["id"] for c in manifest.get("cases", [])]
    if oracle_ids != manifest_ids:
        print(f"error: manifest/oracle case id mismatch: manifest={manifest_ids} oracle={oracle_ids}", file=sys.stderr)
        return 2
    # Merge manifest fields for convenience.
    merged = []
    for c in cases:
        m = manifest_cases[c["id"]]
        merged_case = dict(c)
        merged_case["manifest"] = m
        merged.append(merged_case)
    cases = merged

    selected = {s for s in args.cases.split(",") if s.strip()}
    if selected:
        unknown = selected - {c["id"] for c in cases}
        if unknown:
            print(f"error: unknown case ids: {sorted(unknown)}", file=sys.stderr)
            return 2
        cases = [c for c in cases if c["id"] in selected]

    verify_errors = verify_inputs_and_oracle(manifest, oracle, args)
    if verify_errors:
        for e in verify_errors:
            print(f"error: {e}", file=sys.stderr)
        return 2

    if args.out:
        out = Path(args.out)
    else:
        out = base_dir / "results" / f"long-probe-phase-{utc_stamp()}-pid{os.getpid()}"
    if out.exists():
        print(f"error: output directory already exists (refusing to overwrite): {out}", file=sys.stderr)
        return 2
    raw = out / "raw"
    ensure_dir(raw / "stdout")
    ensure_dir(raw / "stderr")
    ensure_dir(raw / "phases")

    plain_bin = Path(args.plain_bin)
    inst_bin = Path(args.instrumented_bin)
    if not plain_bin.exists():
        print(f"error: plain binary missing: {plain_bin}", file=sys.stderr)
        return 2
    if not inst_bin.exists():
        print(f"error: instrumented binary missing: {inst_bin}", file=sys.stderr)
        return 2

    phase_mod = load_phase_matrix_module()
    phase_collector_path = phase_matrix_script_path()
    outcome_mod = load_process_outcome_module()
    outcome_collector_path = process_outcome_script_path()
    provenance = build_provenance(args, manifest, oracle, plain_bin, inst_bin, cases, phase_collector_path=phase_collector_path)
    provenance["outcome_collector_path"] = str(outcome_collector_path)
    provenance["outcome_collector_sha256"] = sha256_file(outcome_collector_path) if outcome_collector_path.exists() else None
    write_json(out / "provenance.json", provenance)

    samples = []
    comparisons = []
    for iteration in range(1, args.warmups + args.iterations + 1):
        warmup = iteration <= args.warmups
        for case in cases:
            for backend in BACKENDS:
                pair = run_case_backend(phase_mod, args, case, backend, raw, iteration=iteration, warmup=warmup, outcome_mod=outcome_mod)
                for mode in ("plain", "instrumented"):
                    samples.append(pair[mode])
                    # write incremental sample log
                    with (out / "samples.jsonl").open("a", encoding="utf-8") as f:
                        f.write(json.dumps(pair[mode], sort_keys=True) + "\n")
                    if pair[mode].get("phase") is not None:
                        with (out / "phases.jsonl").open("a", encoding="utf-8") as f:
                            f.write(json.dumps(pair[mode]["phase"], sort_keys=True) + "\n")
                comp = compare_plain_instrumented(
                    case,
                    backend,
                    pair["plain"]["validation"],
                    pair["instrumented"]["validation"],
                    plain_nonphase_stderr_sha256=pair["plain"].get("nonphase_stderr_sha256"),
                    instrumented_nonphase_stderr_sha256=pair["instrumented"].get("nonphase_stderr_sha256"),
                )
                comp["iteration"] = iteration
                comp["warmup"] = warmup
                comparisons.append(comp)

    report = aggregate_report(manifest, oracle, samples, comparisons, provenance)
    report["manifest_schema"] = manifest.get("schema")
    report["oracle_schema"] = oracle.get("schema")
    report["cases"] = [c["id"] for c in cases]
    report["backends"] = list(BACKENDS)
    report["output_dir"] = str(out)
    write_json(out / "report.json", report)
    (out / "report.md").write_text(render_report_md(report), encoding="utf-8")

    # print concise status for callers
    print(json.dumps({
        "ok": report["ok"],
        "output_dir": str(out),
        "failures": len(report["failures"]),
        "measured_samples": report["measured_sample_count"],
    }, sort_keys=True))
    return 0 if report["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
