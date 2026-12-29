#!/usr/bin/env python3
"""Bounded smoke/full phase-instrumentation runner (artifact-only).

Runs plain and instrumented pinned eec065f binaries on tiny deterministic probes.
Records per-process samples (wait4/monotonic) and phase JSON emitted by the
instrumented binary. Compares stdout byte-for-byte (plain vs instrumented).

Intended to run inside the pinned parity container. Writes only under --out.
"""
import argparse
import hashlib
import json
import os
import selectors
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))
try:
    import process_outcome as process_outcome_mod
except Exception:
    process_outcome_mod = None

SCHEMA_SAMPLE = "wam.process_sample.v1"
SCHEMA_PHASE = "wam.phase_sample.v1"
GIT_REV = "eec065fe5f473517fd6dd8c9466b2ebdcd11fac1"
DEFAULT_IMAGE_REF = "localhost/mork-parity@sha256:794a6fce4f471efeafdfa5a1408b145f628fa1d5ad00b84b1b9c7c7027d9487f"

PROBES = [
    {"name": "empty", "file": "empty.metta"},
    {"name": "def_only_10", "file": "def_only_10.metta"},
    {"name": "one_runnable_const", "file": "one_runnable_const.metta"},
    {"name": "ten_distinct_runnables", "file": "ten_distinct_runnables.metta"},
]
BACKENDS = ["vm", "wam"]  # order; runner can rotate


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


def read_text(path: str):
    try:
        return Path(path).read_text().strip()
    except OSError:
        return None


def cgroup_info():
    info = {}
    for k, p in (
        ("cpu_max", "/sys/fs/cgroup/cpu.max"),
        ("memory_max", "/sys/fs/cgroup/memory.max"),
        ("cpuset_effective", "/sys/fs/cgroup/cpuset.cpus.effective"),
        ("cgroup_self", "/proc/self/cgroup"),
    ):
        info[k] = read_text(p)
    return info


def cpu_info():
    model = logical = None
    try:
        for line in Path("/proc/cpuinfo").read_text().splitlines():
            if line.startswith("model name") and model is None:
                model = line.split(":", 1)[1].strip()
            if line.startswith("processor"):
                logical = (logical or 0) + 1
    except OSError:
        pass
    return {
        "model": model,
        "logical_cpus": logical,
        "governor_cpu0": read_text("/sys/devices/system/cpu/cpu0/cpufreq/scaling_governor"),
    }


def loadavg():
    try:
        a = os.getloadavg()
        return {"load1": a[0], "load5": a[1], "load15": a[2]}
    except OSError:
        return None


def meminfo():
    out = {}
    try:
        for line in Path("/proc/meminfo").read_text().splitlines():
            if ":" not in line:
                continue
            k, v = line.split(":", 1)
            if k in ("MemAvailable", "MemTotal", "SwapFree"):
                out[k] = v.strip()
    except OSError:
        pass
    return out or None


def ensure_dir(p: Path):
    p.mkdir(parents=True, exist_ok=True)


def write_json(path: Path, obj):
    path.write_text(json.dumps(obj, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def append_jsonl(path: Path, obj):
    with path.open("a", encoding="utf-8") as f:
        f.write(json.dumps(obj, sort_keys=True) + "\n")


def run_one(argv, timeout_s, env=None):
    """Run command, capture stdout/stderr, return dict with timing/rusage."""
    t0 = time.monotonic_ns()
    proc = subprocess.Popen(
        argv,
        stdin=subprocess.DEVNULL,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        env=env,
    )
    stdout_chunks = []
    stderr_chunks = []
    sel = selectors.DefaultSelector()
    assert proc.stdout and proc.stderr
    sel.register(proc.stdout, selectors.EVENT_READ, "out")
    sel.register(proc.stderr, selectors.EVENT_READ, "err")
    timed_out = False
    deadline = time.monotonic() + timeout_s
    # wait4 result
    wait_status = None
    rusage = None

    def try_reap():
        nonlocal wait_status, rusage
        if wait_status is not None:
            return True
        try:
            pid, ws, ru = os.wait4(proc.pid, os.WNOHANG)
        except ChildProcessError:
            wait_status = 0
            rusage = None
            return True
        if pid == 0:
            return False
        wait_status, rusage = ws, ru
        return True

    while True:
        # drain available
        for key, _ in sel.select(timeout=0.05):
            data = os.read(key.fileobj.fileno(), 65536)
            if not data:
                try:
                    sel.unregister(key.fileobj)
                except Exception:
                    pass
                continue
            if key.data == "out":
                stdout_chunks.append(data)
            else:
                stderr_chunks.append(data)
        if try_reap():
            # drain remaining
            while True:
                readable = sel.select(timeout=0)
                if not readable:
                    break
                did = False
                for key, _ in readable:
                    data = os.read(key.fileobj.fileno(), 65536)
                    if not data:
                        try:
                            sel.unregister(key.fileobj)
                        except Exception:
                            pass
                        continue
                    did = True
                    if key.data == "out":
                        stdout_chunks.append(data)
                    else:
                        stderr_chunks.append(data)
                if not did:
                    break
            break
        if time.monotonic() > deadline:
            timed_out = True
            try:
                proc.kill()
            except Exception:
                pass
            # reap
            try:
                pid, ws, ru = os.wait4(proc.pid, 0)
                wait_status, rusage = ws, ru
            except ChildProcessError:
                wait_status = -1
            # drain
            for key, _ in sel.select(timeout=0.05):
                try:
                    data = os.read(key.fileobj.fileno(), 65536)
                except Exception:
                    data = b""
                if data:
                    (stdout_chunks if key.data == "out" else stderr_chunks).append(data)
            break
    t1 = time.monotonic_ns()
    try:
        sel.close()
    except Exception:
        pass
    try:
        if proc.stdout:
            proc.stdout.close()
    except Exception:
        pass
    try:
        if proc.stderr:
            proc.stderr.close()
    except Exception:
        pass

    stdout_b = b"".join(stdout_chunks)
    stderr_b = b"".join(stderr_chunks)
    if wait_status is None:
        rc = -1
    elif os.WIFEXITED(wait_status):
        rc = os.WEXITSTATUS(wait_status)
    elif os.WIFSIGNALED(wait_status):
        rc = -os.WTERMSIG(wait_status)
    else:
        rc = -1
    user_ns = int(rusage.ru_utime * 1e9) if rusage else None
    sys_ns = int(rusage.ru_stime * 1e9) if rusage else None
    maxrss_kb = int(rusage.ru_maxrss) if rusage else None
    return {
        "argv": argv,
        "exit_code": rc,
        "timed_out": timed_out,
        "wall_ns": t1 - t0,
        "user_ns": user_ns,
        "sys_ns": sys_ns,
        "maxrss_kb": maxrss_kb,
        "stdout": stdout_b,
        "stderr": stderr_b,
    }


PHASE_NAMES = ["Startup", "SourceRead", "Parse", "LoadCompileInstall", "QueryLowerCompile", "Execute", "Format"]
PHASE_INT_FIELDS = ["ns", "calls", "segments"]


def is_nonneg_int(v):
    return isinstance(v, int) and not isinstance(v, bool) and v >= 0


def split_lines_bytes_keepends(b: bytes):
    lines = []
    i = 0
    while i < len(b):
        j = b.find(b"\n", i)
        if j == -1:
            lines.append(b[i:])
            break
        lines.append(b[i:j + 1])
        i = j + 1
    if not b:
        return []
    return lines


def _is_phase_marker_candidate(line: bytes) -> bool:
    if b"wam.phase_sample.v1" in line:
        return True
    # Phase-shaped JSON (possibly invalid schema/kind) must be classified invalid, not missing.
    stripped = line.strip()
    if not stripped.startswith(b"{"):
        return False
    return (b'"phases"' in line and (b'"kind"' in line or b'"schema"' in line)) or b'"phase_sample"' in line


def extract_phase_markers(stderr_bytes: bytes):
    """Return (markers, nonphase_bytes).

    markers: list of dicts with raw bytes/parse info. Any phase-marker line
    (schema token or phase-shaped JSON object) is removed from nonphase_bytes;
    malformed/invalid markers are preserved as errors.
    nonphase_bytes preserves original bytes and line endings exactly.
    """
    markers = []
    kept = []
    for line in split_lines_bytes_keepends(stderr_bytes):
        if _is_phase_marker_candidate(line):
            raw = line[:-1] if line.endswith(b"\n") else line
            raw = raw[:-1] if raw.endswith(b"\r") else raw
            marker = {"raw_bytes": raw, "json": None, "parse_error": None}
            try:
                text = raw.decode("utf-8")
            except UnicodeDecodeError as e:
                marker["parse_error"] = f"utf8_decode_error:{e}"
                markers.append(marker)
                continue
            try:
                obj = json.loads(text)
            except Exception as e:
                marker["parse_error"] = f"json_decode_error:{e}"
                markers.append(marker)
                continue
            if not isinstance(obj, dict):
                marker["parse_error"] = "json_not_object"
                markers.append(marker)
                continue
            marker["json"] = obj
            markers.append(marker)
            continue
        kept.append(line)
    return markers, b"".join(kept)


def validate_phase_marker(obj, process_wall_ns=None):
    """Validate a phase marker JSON object.

    Returns (ok, errors, phase_sum_ns).
    Enforces schema/kind, required phase keys, nonnegative integer fields,
    and sum(phases[*].ns) <= wall when wall is known.
    """
    errors = []
    if not isinstance(obj, dict):
        return False, ["marker_not_object"], None
    if obj.get("schema") != SCHEMA_PHASE:
        errors.append(f"bad_schema:{obj.get('schema')!r}")
    if obj.get("kind") != "phase_sample":
        errors.append(f"bad_kind:{obj.get('kind')!r}")
    phases = obj.get("phases")
    if not isinstance(phases, dict):
        errors.append("phases_not_object")
        phases_obj = {}
    else:
        phases_obj = phases
    phase_sum = 0
    sum_known = True
    for name in PHASE_NAMES:
        if name not in phases_obj:
            errors.append(f"missing_phase:{name}")
            sum_known = False
            continue
        pv = phases_obj[name]
        if not isinstance(pv, dict):
            errors.append(f"phase_not_object:{name}")
            sum_known = False
            continue
        for f in PHASE_INT_FIELDS:
            if f not in pv:
                errors.append(f"missing_field:{name}.{f}")
                if f == "ns":
                    sum_known = False
            elif not is_nonneg_int(pv[f]):
                errors.append(f"bad_field:{name}.{f}")
                if f == "ns":
                    sum_known = False
        if isinstance(pv, dict) and is_nonneg_int(pv.get("ns")):
            phase_sum += int(pv["ns"])
    if not sum_known:
        phase_sum = None
    wall = process_wall_ns
    if wall is not None:
        if not is_nonneg_int(wall):
            errors.append(f"bad_process_wall_ns:{wall!r}")
        elif phase_sum is not None and phase_sum > wall:
            errors.append(f"phase_sum_exceeds_wall:sum={phase_sum}:wall={wall}")
    return (len(errors) == 0), errors, phase_sum


def extract_phase_json(stderr_bytes: bytes):
    """Backward-compatible: return last valid JSON marker object or None."""
    markers, _nonphase = extract_phase_markers(stderr_bytes)
    found = None
    for m in markers:
        if m.get("json") is not None and m.get("parse_error") is None:
            found = m["json"]
    return found


def median(vals):
    if not vals:
        return None
    s = sorted(vals)
    m = len(s) // 2
    if len(s) % 2:
        return s[m]
    return (s[m - 1] + s[m]) / 2


def compute_overhead_acceptance(records, phase_records, probes, backends, overhead_threshold_pct=10.0):
    """Compute overhead using matched valid iterations.

    A matched valid pair is the same (probe, backend, iteration), measured
    (not warmup), where both plain and instrumented samples exist, both have
    oracle_pass True, both have no timeout/nonzero exit, stdout parity ok for
    instrumented, stderr-nonphase parity ok for instrumented, and the
    instrumented phase record is present and phase_valid.

    Acceptance fails when: overhead > threshold, invalid phase records,
    parity failures, or no valid pairs.
    """
    measured = [r for r in records if not r.get("warmup")]
    measured_phase = [r for r in phase_records if not r.get("warmup")]

    def _outcome_kind(rec):
        o = rec.get("outcome")
        if isinstance(o, dict) and o.get("kind"):
            return o["kind"]
        if rec.get("timed_out"):
            return "timeout"
        rc = rec.get("exit_code")
        if isinstance(rc, int) and rc < 0:
            return "process_abort"
        if rc == 0:
            return "ok"
        return "command_failure"

    invalid_phase = []
    process_outcome_failures = []
    for r in measured_phase:
        outcome_kind = _outcome_kind(r)
        if not r.get("phase_profile_present", False):
            # Missing phase marker is only an instrumentation/collection failure when the process
            # completed normally. For abort/timeout/command failure, absence is expected.
            if r.get("expected_missing_phase") or outcome_kind in ("process_abort", "timeout", "command_failure"):
                pass
            else:
                invalid_phase.append({"probe": r.get("probe"), "backend": r.get("backend"), "iteration": r.get("iteration"), "reason": "missing_phase_marker"})
        elif not r.get("phase_valid", False):
            invalid_phase.append({"probe": r.get("probe"), "backend": r.get("backend"), "iteration": r.get("iteration"), "reason": "invalid_phase", "errors": r.get("phase_errors")})

    parity_failures = []
    for r in measured:
        outcome_kind = _outcome_kind(r)
        if r.get("binary") == "instrumented":
            if r.get("stdout_parity_ok") is False:
                # Suppress secondary parity noise when process outcome already explains failure.
                if outcome_kind == "ok":
                    parity_failures.append({"probe": r.get("probe"), "backend": r.get("backend"), "iteration": r.get("iteration"), "reason": "stdout_parity"})
            if r.get("stderr_nonphase_parity_ok") is False:
                if outcome_kind == "ok":
                    parity_failures.append({"probe": r.get("probe"), "backend": r.get("backend"), "iteration": r.get("iteration"), "reason": "stderr_nonphase_parity"})
        if outcome_kind != "ok":
            process_outcome_failures.append({
                "probe": r.get("probe"), "backend": r.get("backend"), "iteration": r.get("iteration"),
                "kind": r.get("binary"), "reason": outcome_kind,
                "exit_code": r.get("exit_code"), "timed_out": r.get("timed_out"),
                "stderr_subclass": (r.get("outcome") or {}).get("stderr_subclass"),
            })
            continue
        if not r.get("oracle_pass", False):
            parity_failures.append({"probe": r.get("probe"), "backend": r.get("backend"), "iteration": r.get("iteration"), "kind": r.get("binary"), "reason": "oracle_fail"})

    phase_by_key = {}
    for r in measured_phase:
        key = (r.get("probe"), r.get("backend"), r.get("iteration"))
        phase_by_key[key] = r

    rows = []
    all_pairs = []
    over_threshold = []
    for probe in probes:
        for backend in backends:
            plain_by_it = {}
            inst_by_it = {}
            for r in measured:
                if r.get("probe") != probe["name"] or r.get("backend") != backend:
                    continue
                if r.get("binary") == "plain":
                    plain_by_it[r.get("iteration")] = r
                elif r.get("binary") == "instrumented":
                    inst_by_it[r.get("iteration")] = r
            matched = []
            for it in sorted(set(plain_by_it) & set(inst_by_it)):
                p = plain_by_it[it]
                ins = inst_by_it[it]
                phase = phase_by_key.get((probe["name"], backend, it))
                phase_ok = bool(phase and phase.get("phase_profile_present") and phase.get("phase_valid"))
                valid = bool(
                    p.get("oracle_pass") and ins.get("oracle_pass")
                    and p.get("exit_code") == 0 and ins.get("exit_code") == 0
                    and not p.get("timed_out") and not ins.get("timed_out")
                    and ins.get("stdout_parity_ok") is True
                    and ins.get("stderr_nonphase_parity_ok") is True
                    and phase_ok
                )
                pair = {
                    "probe": probe["name"],
                    "backend": backend,
                    "iteration": it,
                    "plain_wall_ns": p.get("wall_ns"),
                    "instrumented_wall_ns": ins.get("wall_ns"),
                    "plain_user_ns": p.get("user_ns"),
                    "instrumented_user_ns": ins.get("user_ns"),
                    "valid": valid,
                    "phase_valid": phase_ok,
                    "oracle_pass_plain": p.get("oracle_pass"),
                    "oracle_pass_instrumented": ins.get("oracle_pass"),
                }
                if valid and p.get("wall_ns") is not None and ins.get("wall_ns") is not None and p["wall_ns"] > 0:
                    pair["overhead_pct"] = (ins["wall_ns"] - p["wall_ns"]) * 100.0 / p["wall_ns"]
                else:
                    pair["overhead_pct"] = None
                matched.append(pair)
                all_pairs.append(pair)
            valid_pairs = [x for x in matched if x["valid"] and x["overhead_pct"] is not None]
            overheads = [x["overhead_pct"] for x in valid_pairs]
            ov_median = median(overheads)
            ov_max = max(overheads) if overheads else None
            row = {
                "probe": probe["name"],
                "backend": backend,
                "matched_pairs": len(matched),
                "valid_pairs": len(valid_pairs),
                "plain_median_wall_ns": median([x["plain_wall_ns"] for x in valid_pairs]),
                "instrumented_median_wall_ns": median([x["instrumented_wall_ns"] for x in valid_pairs]),
                "overhead_median_pct": ov_median,
                "overhead_max_pct": ov_max,
                "plain_median_user_ns": median([x["plain_user_ns"] for x in valid_pairs if x.get("plain_user_ns") is not None]),
                "instrumented_median_user_ns": median([x["instrumented_user_ns"] for x in valid_pairs if x.get("instrumented_user_ns") is not None]),
            }
            rows.append(row)
            if len(valid_pairs) == 0:
                over_threshold.append({"probe": probe["name"], "backend": backend, "reason": "no_valid_pairs"})
            if ov_median is not None and ov_median > overhead_threshold_pct:
                over_threshold.append({"probe": probe["name"], "backend": backend, "reason": "median_overhead_gt_threshold", "overhead_median_pct": ov_median, "threshold_pct": overhead_threshold_pct})
            if ov_max is not None and ov_max > overhead_threshold_pct:
                # record but median is the gate; keep max visible
                row["overhead_max_exceeds_threshold"] = True
            else:
                row["overhead_max_exceeds_threshold"] = False

    no_valid_pairs = not any(r["valid_pairs"] > 0 for r in rows)
    # dedupe parity failures for reporting (keep raw count separately)
    acceptance = {
        "threshold_pct": overhead_threshold_pct,
        "gate": "median overhead of matched valid iterations per probe/backend <= threshold; no invalid phase records; no parity/oracle failures; no process outcome failures; at least one valid pair overall",
        "pass": (len(invalid_phase) == 0 and len(parity_failures) == 0 and len(process_outcome_failures) == 0 and not no_valid_pairs and not any(x.get("reason") == "median_overhead_gt_threshold" for x in over_threshold) and not any(x.get("reason") == "no_valid_pairs" for x in over_threshold)),
        "invalid_phase_record_count": len(invalid_phase),
        "parity_or_oracle_failure_count": len(parity_failures),
        "process_outcome_failure_count": len(process_outcome_failures),
        "no_valid_pairs": no_valid_pairs,
        "over_threshold_or_no_pairs": over_threshold,
        "rows": rows,
        "matched_pairs_raw": all_pairs,
        "invalid_phase_records": invalid_phase,
        "parity_or_oracle_failures": parity_failures,
        "process_outcome_failures": process_outcome_failures,
    }
    return acceptance


def strip_phase_json_lines(stderr_bytes: bytes):
    """Return stderr bytes with phase-marker lines removed.

    Comparison must be on original bytes with no newline/UTF-8 normalization.
    Any line containing the phase marker token is removed (including malformed).
    """
    _markers, nonphase = extract_phase_markers(stderr_bytes)
    return nonphase


def maybe_sha256_file(path: Path):
    try:
        return sha256_file(path) if path.exists() else None
    except OSError:
        return None


def sha256_tree(path: Path, max_files=5000):
    """Deterministic hash of file contents under path (bounded, skips target/.git)."""
    if not path or not path.exists() or not path.is_dir():
        return None
    h = hashlib.sha256()
    count = 0
    for p in sorted(path.rglob("*")):
        if not p.is_file():
            continue
        rel = p.relative_to(path).as_posix()
        # skip common build dirs
        if rel.startswith("target/") or rel.startswith(".git/"):
            continue
        h.update(rel.encode("utf-8"))
        h.update(b"\0")
        try:
            h.update(sha256_file(p).encode("utf-8"))
        except OSError:
            h.update(b"<unreadable>")
        h.update(b"\n")
        count += 1
        if count >= max_files:
            h.update(b"<truncated>\n")
            break
    h.update(f"files={count}\n".encode("utf-8"))
    return h.hexdigest()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", required=True)
    ap.add_argument("--plain-bin", required=True)
    ap.add_argument("--instrumented-bin", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--smoke", action="store_true")
    ap.add_argument("--warmups", type=int, default=1)
    ap.add_argument("--iterations", type=int, default=6)
    ap.add_argument("--timeout-cap", type=float, default=30.0)
    ap.add_argument("--taskset-cpu", default="0")
    ap.add_argument("--execution-mode", default="host", choices=["host", "container", "unknown"],
                    help="Actual execution environment. 'host' means binaries ran on host; image ref is not claimed as execution.")
    ap.add_argument("--image-ref", default=DEFAULT_IMAGE_REF,
                    help="Container image reference for provenance; only claimed as execution environment when --execution-mode=container.")
    ap.add_argument("--patch-file", default="",
                    help="Patch file path (relative to root or absolute) to hash for provenance.")
    ap.add_argument("--source-tree", default="",
                    help="Instrumented source tree path to record for provenance.")
    ap.add_argument("--plain-source-tree", default="",
                    help="Plain source tree path to record for provenance.")
    args = ap.parse_args()

    if args.smoke:
        args.warmups = min(args.warmups, 1)
        args.iterations = min(args.iterations, 1)

    root = Path(args.root)
    out = Path(args.out)
    if out.exists():
        print(f"error: output directory already exists (refusing to overwrite evidence): {out}", file=sys.stderr)
        sys.exit(2)
    raw = out / "raw"
    ensure_dir(raw / "stdout")
    ensure_dir(raw / "stderr")
    ensure_dir(raw / "phases")

    run_id = utc_stamp()
    started = utc_now()
    load_start = loadavg()
    mem_start = meminfo()

    plain_bin = Path(args.plain_bin)
    inst_bin = Path(args.instrumented_bin)
    inputs_dir = root / ".scratch/wam-component-profiling/phase-instrumentation/inputs"

    # probe arg construction
    def argv_for(backend, binary, probe_file):
        base = ["taskset", "-c", args.taskset_cpu, str(binary)]
        if backend == "wam":
            base.append("--wam")
        base.append(str(probe_file))
        return base

    # golden outputs: run plain once per probe/backend
    goldens = {}
    for probe in PROBES:
        for backend in BACKENDS:
            key = (probe["name"], backend)
            pf = inputs_dir / probe["file"]
            r = run_one(argv_for(backend, plain_bin, pf), args.timeout_cap)
            goldens[key] = {
                "stdout": r["stdout"],
                "stdout_sha256": sha256_bytes(r["stdout"]),
                "stderr_sha256": sha256_bytes(r["stderr"]),
                "exit_code": r["exit_code"],
                "timed_out": r["timed_out"],
            }
            # save golden
            (raw / "stdout" / f"golden-{backend}-{probe['name']}.out").write_bytes(r["stdout"])
            (raw / "stderr" / f"golden-{backend}-{probe['name']}.err").write_bytes(r["stderr"])

    samples_path = out / "samples.jsonl"
    phases_path = out / "phases.jsonl"
    if samples_path.exists():
        samples_path.unlink()
    if phases_path.exists():
        phases_path.unlink()

    records = []
    phase_records = []

    # run matrix: warmups then measured, rotate backend order by iteration
    total_iters = args.warmups + args.iterations
    for it in range(total_iters):
        warmup = it < args.warmups
        # rotate: even iterations vm,wam; odd wam,vm
        backends = BACKENDS if (it % 2 == 0) else list(reversed(BACKENDS))
        for probe in PROBES:
            pf = inputs_dir / probe["file"]
            input_sha = sha256_file(pf)
            for backend in backends:
                plain_ref = None
                for kind, binary in (("plain", plain_bin), ("instrumented", inst_bin)):
                    argv = argv_for(backend, binary, pf)
                    env = os.environ.copy()
                    env["RUSTC_BOOTSTRAP"] = "1"
                    env["RUSTFLAGS"] = "-C target-cpu=native"
                    sidecar = raw / "phases" / f"{run_id}-{kind}-{backend}-{probe['name']}-it{it}.jsonl"
                    if kind == "instrumented":
                        env["MORK_PHASE_PROFILE"] = "1"
                        env["MORK_PHASE_RUN_ID"] = run_id
                        env["MORK_PHASE_GIT_REV"] = GIT_REV
                        env["MORK_PHASE_BACKEND"] = backend
                        env["MORK_PHASE_BINARY"] = kind
                        env["MORK_PHASE_PROBE"] = probe["name"]
                        env["MORK_PHASE_INPUT_SHA256"] = input_sha
                        env["MORK_PHASE_PROFILE_OUT"] = str(sidecar)
                    else:
                        env.pop("MORK_PHASE_PROFILE", None)
                        env.pop("MORK_PHASE_PROFILE_OUT", None)

                    r = run_one(argv, args.timeout_cap, env=env)
                    stdout_sha = sha256_bytes(r["stdout"])
                    stderr_sha = sha256_bytes(r["stderr"])
                    golden = goldens[(probe["name"], backend)]
                    stderr_stripped = strip_phase_json_lines(r["stderr"])
                    stderr_stripped_sha = sha256_bytes(stderr_stripped)
                    outcome = None
                    if process_outcome_mod is not None:
                        outcome = process_outcome_mod.classify_process_outcome(r["exit_code"], r["timed_out"], r["stderr"])
                        outcome["stderr_sha256"] = stderr_sha
                    oracle_pass = (
                        (not r["timed_out"])
                        and r["exit_code"] == 0
                        and stdout_sha == golden["stdout_sha256"]
                    )
                    # enforce plain/instrumented parity for stdout and non-instrumentation stderr
                    stdout_parity_ok = None
                    stderr_nonphase_parity_ok = None
                    if kind == "plain":
                        plain_ref = {"stdout_sha256": stdout_sha, "stderr_stripped_sha256": stderr_stripped_sha, "exit_code": r["exit_code"], "timed_out": r["timed_out"]}
                    else:
                        if plain_ref is not None:
                            stdout_parity_ok = (stdout_sha == plain_ref["stdout_sha256"])
                            stderr_nonphase_parity_ok = (stderr_stripped_sha == plain_ref["stderr_stripped_sha256"])
                            # oracle requires parity too
                            oracle_pass = oracle_pass and stdout_parity_ok and stderr_nonphase_parity_ok

                    sample = {
                        "schema": SCHEMA_SAMPLE,
                        "kind": "process_sample",
                        "run_id": run_id,
                        "git_rev": GIT_REV,
                        "probe": probe["name"],
                        "backend": backend,
                        "binary": kind,
                        "iteration": it,
                        "warmup": warmup,
                        "argv": r["argv"],
                        "input": str(pf),
                        "input_sha256": input_sha,
                        "exit_code": r["exit_code"],
                        "timed_out": r["timed_out"],
                        "oracle_pass": oracle_pass,
                        "stdout_sha256": stdout_sha,
                        "stderr_sha256": stderr_sha,
                        "stderr_nonphase_sha256": stderr_stripped_sha,
                        "golden_stdout_sha256": golden["stdout_sha256"],
                        "stdout_parity_ok": stdout_parity_ok,
                        "stderr_nonphase_parity_ok": stderr_nonphase_parity_ok,
                        "wall_ns": r["wall_ns"],
                        "user_ns": r["user_ns"],
                        "sys_ns": r["sys_ns"],
                        "maxrss_kb": r["maxrss_kb"],
                    }
                    if outcome is not None:
                        sample["outcome"] = outcome
                    append_jsonl(samples_path, sample)
                    records.append(sample)

                    # save raw
                    tag = f"{'warmup' if warmup else 'meas'}-it{it}-{kind}-{backend}-{probe['name']}"
                    (raw / "stdout" / f"{tag}.out").write_bytes(r["stdout"])
                    (raw / "stderr" / f"{tag}.err").write_bytes(r["stderr"])

                    # phase record
                    if kind == "instrumented":
                        # prefer sidecar, but validate marker JSON/schema/kind/fields.
                        sidecar_bytes = sidecar.read_bytes() if sidecar.exists() else b""
                        sidecar_markers, _sidecar_nonphase = extract_phase_markers(sidecar_bytes)
                        stderr_markers, _stderr_nonphase = extract_phase_markers(r["stderr"])
                        markers = sidecar_markers if sidecar_markers else stderr_markers
                        marker_source = "sidecar" if sidecar_markers else ("stderr" if stderr_markers else "none")

                        selected = None
                        parse_errors = []
                        for m in markers:
                            if m.get("parse_error"):
                                parse_errors.append(m["parse_error"])
                            if m.get("json") is not None and m.get("parse_error") is None:
                                selected = m  # last valid JSON marker

                        # malformed marker present but no valid JSON object selected -> error
                        malformed = [m for m in markers if m.get("parse_error")]
                        if selected is None:
                            if malformed:
                                bad = malformed[-1]
                                marker_raw = bad.get("raw_bytes", b"")
                                rec = {
                                    "schema": SCHEMA_PHASE,
                                    "kind": "phase_sample_invalid",
                                    "run_id": run_id,
                                    "git_rev": GIT_REV,
                                    "probe": probe["name"],
                                    "backend": backend,
                                    "binary": kind,
                                    "iteration": it,
                                    "warmup": warmup,
                                    "oracle_pass": oracle_pass,
                                    "process_wall_ns": r["wall_ns"],
                                    "process_user_ns": r["user_ns"],
                                    "process_sys_ns": r["sys_ns"],
                                    "maxrss_kb": r["maxrss_kb"],
                                    "exit_code": r["exit_code"],
                                    "timed_out": r["timed_out"],
                                    "input_sha256": input_sha,
                                    "stdout_sha256": stdout_sha,
                                    "stderr_sha256": stderr_sha,
                                    "partial": True,
                                    "phase_profile_present": True,
                                    "phase_valid": False,
                                    "phase_errors": [bad.get("parse_error")],
                                    "phase_marker_source": marker_source,
                                    "marker_raw_utf8": marker_raw.decode("utf-8", errors="replace"),
                                    "marker_raw_sha256": sha256_bytes(marker_raw),
                                }
                                if outcome is not None:
                                    rec["outcome"] = outcome
                                append_jsonl(phases_path, rec)
                                phase_records.append(rec)
                            else:
                                outcome_kind = (outcome or {}).get("kind", "ok")
                                missing = {
                                    "schema": SCHEMA_PHASE,
                                    "kind": "phase_sample_missing",
                                    "run_id": run_id,
                                    "git_rev": GIT_REV,
                                    "probe": probe["name"],
                                    "backend": backend,
                                    "binary": kind,
                                    "iteration": it,
                                    "warmup": warmup,
                                    "oracle_pass": oracle_pass,
                                    "process_wall_ns": r["wall_ns"],
                                    "process_user_ns": r["user_ns"],
                                    "process_sys_ns": r["sys_ns"],
                                    "maxrss_kb": r["maxrss_kb"],
                                    "exit_code": r["exit_code"],
                                    "timed_out": r["timed_out"],
                                    "input_sha256": input_sha,
                                    "stdout_sha256": stdout_sha,
                                    "stderr_sha256": stderr_sha,
                                    "partial": True,
                                    "phase_profile_present": False,
                                    "phase_valid": False,
                                    "phase_errors": ["missing_phase_marker"],
                                    "phase_marker_source": marker_source,
                                }
                                if outcome is not None:
                                    missing["outcome"] = outcome
                                # A process abort/timeout/command failure can legitimately produce no phase marker.
                                # Do not classify this as an independent missing-phase instrumentation failure.
                                if outcome_kind in ("process_abort", "timeout", "command_failure"):
                                    missing["expected_missing_phase"] = True
                                    missing["phase_errors"] = [f"missing_phase_due_to_{outcome_kind}"]
                                append_jsonl(phases_path, missing)
                                phase_records.append(missing)
                        else:
                            phase_obj = dict(selected["json"])
                            # augment with runner-known fields
                            phase_obj["run_id"] = run_id
                            phase_obj["git_rev"] = GIT_REV
                            phase_obj["probe"] = probe["name"]
                            phase_obj["backend"] = backend
                            phase_obj["binary"] = kind
                            phase_obj["iteration"] = it
                            phase_obj["warmup"] = warmup
                            phase_obj["oracle_pass"] = oracle_pass
                            phase_obj["process_wall_ns"] = r["wall_ns"]
                            phase_obj["process_user_ns"] = r["user_ns"]
                            phase_obj["process_sys_ns"] = r["sys_ns"]
                            phase_obj["maxrss_kb"] = r["maxrss_kb"]
                            phase_obj["exit_code"] = r["exit_code"]
                            phase_obj["timed_out"] = r["timed_out"]
                            phase_obj["input_sha256"] = input_sha
                            phase_obj["stdout_sha256"] = stdout_sha
                            phase_obj["stderr_sha256"] = stderr_sha
                            phase_obj["partial"] = bool(r["timed_out"] or r["exit_code"] != 0)
                            phase_obj["phase_profile_present"] = True
                            phase_obj["phase_marker_source"] = marker_source
                            valid, errors, phase_sum = validate_phase_marker(phase_obj, process_wall_ns=r["wall_ns"])
                            phase_obj["phase_valid"] = valid
                            phase_obj["phase_errors"] = errors
                            phase_obj["phase_sum_ns"] = phase_sum
                            if malformed:
                                # marker line existed but was malformed too; keep as error context
                                phase_obj["phase_marker_parse_errors"] = parse_errors
                                phase_obj["phase_valid"] = False
                                phase_obj["phase_errors"] = errors + [f"malformed_marker_present:{e}" for e in parse_errors]
                            if not phase_obj["phase_valid"]:
                                phase_obj["partial"] = True
                            if outcome is not None:
                                phase_obj["outcome"] = outcome
                            append_jsonl(phases_path, phase_obj)
                            phase_records.append(phase_obj)

    # report
    patch_path = Path(args.patch_file) if args.patch_file else None
    if patch_path and not patch_path.is_absolute():
        patch_path = (Path(args.root) / patch_path)
    src_tree = Path(args.source_tree) if args.source_tree else None
    if src_tree and not src_tree.is_absolute():
        src_tree = (Path(args.root) / src_tree)
    plain_src_tree = Path(args.plain_source_tree) if args.plain_source_tree else None
    if plain_src_tree and not plain_src_tree.is_absolute():
        plain_src_tree = (Path(args.root) / plain_src_tree)

    report = {
        "run_id": run_id,
        "started": started,
        "ended": utc_now(),
        "git_rev": GIT_REV,
        "execution_mode": args.execution_mode,
        "image_ref": args.image_ref,
        "image_execution_claimed": args.execution_mode == "container",
        "image": args.image_ref if args.execution_mode == "container" else None,
        "image_note": ("container image is the execution environment" if args.execution_mode == "container"
                       else "image ref recorded for provenance only; binaries executed on host, not inside this container image"),
        "execution_mode_note": "execution_mode is the actual runner environment; image_ref is provenance metadata and does not prove container execution unless execution_mode=container",
        "smoke": args.smoke,
        "warmups": args.warmups,
        "iterations": args.iterations,
        "timeout_cap_s": args.timeout_cap,
        "taskset_cpu": args.taskset_cpu,
        "plain_bin": str(plain_bin),
        "instrumented_bin": str(inst_bin),
        "plain_bin_sha256": sha256_file(plain_bin) if plain_bin.exists() else None,
        "instrumented_bin_sha256": sha256_file(inst_bin) if inst_bin.exists() else None,
        "plain_source_tree": str(plain_src_tree) if plain_src_tree else None,
        "instrumented_source_tree": str(src_tree) if src_tree else None,
        "plain_source_tree_sha256": sha256_tree(plain_src_tree) if plain_src_tree else None,
        "instrumented_source_tree_sha256": sha256_tree(src_tree) if src_tree else None,
        "patch_file": str(patch_path) if patch_path else None,
        "patch_sha256": maybe_sha256_file(patch_path) if patch_path else None,
        "loadavg_start": load_start,
        "loadavg_end": loadavg(),
        "meminfo_start": mem_start,
        "meminfo_end": meminfo(),
        "cpu": cpu_info(),
        "cgroup": cgroup_info(),
        "goldens": {f"{k[1]}::{k[0]}": {kk: vv for kk, vv in v.items() if kk != "stdout"} for k, v in goldens.items()},
    }

    # summary markdown
    lines = []
    lines.append(f"# Phase instrumentation smoke report ({run_id})")
    lines.append("")
    lines.append(f"- git_rev: `{GIT_REV}`")
    lines.append(f"- execution_mode: `{args.execution_mode}` (image execution claimed: `{report['image_execution_claimed']}`)")
    lines.append(f"- image_ref (provenance only unless container): `{args.image_ref}`")
    lines.append(f"- smoke: `{args.smoke}` warmups={args.warmups} iterations={args.iterations} timeout={args.timeout_cap}s taskset_cpu={args.taskset_cpu}")
    lines.append(f"- plain_bin_sha256: `{report['plain_bin_sha256']}`")
    lines.append(f"- instrumented_bin_sha256: `{report['instrumented_bin_sha256']}`")
    lines.append(f"- plain_source_tree: `{report['plain_source_tree']}`")
    lines.append(f"- instrumented_source_tree: `{report['instrumented_source_tree']}`")
    lines.append(f"- plain_source_tree_sha256: `{report.get('plain_source_tree_sha256')}`")
    lines.append(f"- instrumented_source_tree_sha256: `{report.get('instrumented_source_tree_sha256')}`")
    lines.append(f"- patch_file: `{report['patch_file']}`")
    lines.append(f"- patch_sha256: `{report['patch_sha256']}`")
    lines.append(f"- plain_bin_sha256: `{report['plain_bin_sha256']}`")
    lines.append(f"- instrumented_bin_sha256: `{report['instrumented_bin_sha256']}`")
    lines.append("")

    # correctness
    lines.append("## Correctness (stdout parity / exit / timeout / stderr-nonphase parity)")
    lines.append("")
    lines.append("Nonphase stderr parity compares original bytes after removing phase-marker lines only (no newline/UTF-8 normalization).")
    lines.append("")
    lines.append("| probe | backend | kind | samples | oracle_pass | nonzero | timeout | missing_phase | invalid_phase | stdout_parity_fail | stderr_nonphase_parity_fail |")
    lines.append("|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|")
    missing_or_partial_flags = []
    for probe in PROBES:
        for backend in BACKENDS:
            for kind in ("plain", "instrumented"):
                rs = [r for r in records if r["probe"] == probe["name"] and r["backend"] == backend and r["binary"] == kind and not r["warmup"]]
                op = sum(1 for r in rs if r["oracle_pass"])
                nz = sum(1 for r in rs if r["exit_code"] != 0)
                to = sum(1 for r in rs if r["timed_out"])
                mp = 0
                invalid = 0
                partial = 0
                if kind == "instrumented":
                    prs = [r for r in phase_records if r.get("probe") == probe["name"] and r.get("backend") == backend and not r.get("warmup")]
                    mp = sum(1 for r in prs if not r.get("phase_profile_present", False) and not r.get("expected_missing_phase"))
                    expected_mp = sum(1 for r in prs if not r.get("phase_profile_present", False) and r.get("expected_missing_phase"))
                    invalid = sum(1 for r in prs if r.get("phase_profile_present", False) and not r.get("phase_valid", False))
                    partial = sum(1 for r in prs if r.get("partial"))
                    if mp or invalid or (partial and not expected_mp):
                        missing_or_partial_flags.append(f"{probe['name']}/{backend}: missing_phase={mp} invalid_phase={invalid} partial={partial} expected_missing_due_to_process_outcome={expected_mp}")
                    elif expected_mp:
                        missing_or_partial_flags.append(f"{probe['name']}/{backend}: expected_missing_due_to_process_outcome={expected_mp} (process abort/timeout/nonzero)")
                spf = sum(1 for r in rs if r.get("stdout_parity_ok") is False)
                epf = sum(1 for r in rs if r.get("stderr_nonphase_parity_ok") is False)
                lines.append(f"| {probe['name']} | {backend} | {kind} | {len(rs)} | {op}/{len(rs)} | {nz} | {to} | {mp} | {invalid} | {spf} | {epf} |")
    lines.append("")
    if missing_or_partial_flags:
        lines.append("**FLAGS: missing/invalid/partial phase records present**")
        for f in missing_or_partial_flags:
            lines.append(f"- {f}")
        lines.append("")
    else:
        lines.append("**FLAGS: no missing/invalid/partial phase records in measured samples.**")
        lines.append("")

    # overhead / acceptance
    acceptance = compute_overhead_acceptance(records, phase_records, PROBES, BACKENDS, overhead_threshold_pct=10.0)
    report["acceptance"] = {k: v for k, v in acceptance.items() if k not in ("matched_pairs_raw",)}
    report["acceptance_raw_pairs"] = acceptance["matched_pairs_raw"]
    write_json(out / "provenance.json", report)

    lines.append("## Acceptance (overhead gate)")
    lines.append("")
    lines.append(f"- gate: {acceptance['gate']}")
    lines.append(f"- threshold_pct: {acceptance['threshold_pct']}")
    lines.append(f"- PASS: `{acceptance['pass']}`")
    lines.append(f"- invalid_phase_record_count: {acceptance['invalid_phase_record_count']}")
    lines.append(f"- parity_or_oracle_failure_count: {acceptance['parity_or_oracle_failure_count']}")
    lines.append(f"- process_outcome_failure_count: {acceptance.get('process_outcome_failure_count', 0)}")
    lines.append(f"- no_valid_pairs: {acceptance['no_valid_pairs']}")
    if acceptance.get("process_outcome_failures"):
        lines.append("- process outcomes:")
        for f in acceptance["process_outcome_failures"]:
            lines.append(f"  - {f}")
    if acceptance["over_threshold_or_no_pairs"]:
        lines.append("- flags:")
        for f in acceptance["over_threshold_or_no_pairs"]:
            lines.append(f"  - {f}")
    lines.append("")

    lines.append("## Overhead (matched valid iterations only)")
    lines.append("")
    lines.append("Valid pair = same probe/backend/iteration, measured, plain+instrumented oracle_pass, exit 0, no timeout, stdout parity ok, stderr-nonphase parity ok (original bytes), instrumented phase present+valid (schema/kind/required keys/nonnegative ints/sum<=wall). Raw per-pair records preserved in provenance.json `acceptance_raw_pairs`.")
    lines.append("")
    lines.append("| probe | backend | matched pairs | valid pairs | plain median wall ns | instr median wall ns | overhead median % | overhead max % | >10% | plain median user ns | instr median user ns |")
    lines.append("|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|")
    for row in acceptance["rows"]:
        ov = row["overhead_median_pct"]
        ovmax = row["overhead_max_pct"]
        flag = "YES" if (ov is not None and ov > acceptance["threshold_pct"]) or row["valid_pairs"] == 0 else ""
        ov_s = f"{ov:.2f}%" if ov is not None else "n/a"
        ovmax_s = f"{ovmax:.2f}%" if ovmax is not None else "n/a"
        lines.append(f"| {row['probe']} | {row['backend']} | {row['matched_pairs']} | {row['valid_pairs']} | {row['plain_median_wall_ns']} | {row['instrumented_median_wall_ns']} | {ov_s} | {ovmax_s} | {flag} | {row['plain_median_user_ns']} | {row['instrumented_median_user_ns']} |")
    lines.append("")
    if not acceptance["pass"]:
        lines.append("**ACCEPTANCE FAIL**: overhead/validity gate not satisfied (see flags/counts above). Instrumented timings are not production timings.")
    else:
        lines.append("**ACCEPTANCE PASS**: no invalid phase records, no parity/oracle failures, valid matched pairs present, median overhead <= 10%.")
    lines.append("")

    # phase sums / residuals
    lines.append("## Phase sums / residuals (instrumented, measured, oracle_pass)")
    lines.append("")
    lines.append("Unmeasured residual is reported as `process_wall_ns - sum(phases[*].ns)` only. No cause is inferred.")
    lines.append("")
    lines.append("| probe | backend | n | median process wall ns | median phase-sum ns | median residual ns | residual % of wall | max(sum-wall)/wall |")
    lines.append("|---|---|---:|---:|---:|---:|---:|---:|")
    for probe in PROBES:
        for backend in BACKENDS:
            rs = [r for r in phase_records if r.get("probe") == probe["name"] and r.get("backend") == backend and not r.get("warmup") and r.get("oracle_pass") and r.get("phase_profile_present") and r.get("phase_valid", True) and isinstance(r.get("phases"), dict)]
            if not rs:
                lines.append(f"| {probe['name']} | {backend} | 0 | n/a | n/a | n/a | n/a | n/a |")
                continue
            walls = []
            sums = []
            residuals = []
            ratios = []
            for r in rs:
                wall = r.get("process_wall_ns")
                s = 0
                for _k, v in r["phases"].items():
                    if isinstance(v, dict):
                        s += int(v.get("ns", 0))
                if wall is None:
                    continue
                walls.append(wall)
                sums.append(s)
                residuals.append(wall - s)
                ratios.append((s - wall) / wall if wall else 0.0)
            mw = median(walls)
            ms = median(sums)
            mr = median(residuals)
            rp = (mr * 100.0 / mw) if mw else None
            max_ratio = max(ratios) if ratios else None
            lines.append(f"| {probe['name']} | {backend} | {len(rs)} | {mw} | {ms} | {mr} | {rp:.2f}% | {max_ratio:.6f} |")
    lines.append("")

    # phase breakdown medians
    lines.append("## Phase medians (instrumented, measured, oracle_pass, ns)")
    lines.append("")
    phase_names = ["Startup", "SourceRead", "Parse", "LoadCompileInstall", "QueryLowerCompile", "Execute", "Format"]
    header = "| probe | backend | " + " | ".join([f"{p} ns" for p in phase_names] + [f"{p} calls" for p in phase_names]) + " |"
    sep = "|---|---|" + "|".join(["---:"] * (2 * len(phase_names))) + "|"
    lines.append(header)
    lines.append(sep)
    for probe in PROBES:
        for backend in BACKENDS:
            rs = [r for r in phase_records if r.get("probe") == probe["name"] and r.get("backend") == backend and not r.get("warmup") and r.get("oracle_pass") and r.get("phase_profile_present") and r.get("phase_valid", True) and isinstance(r.get("phases"), dict)]
            if not rs:
                continue
            row = [probe["name"], backend]
            for p in phase_names:
                vals = [int(r["phases"].get(p, {}).get("ns", 0)) for r in rs]
                row.append(str(median(vals)))
            for p in phase_names:
                vals = [int(r["phases"].get(p, {}).get("calls", 0)) for r in rs]
                row.append(str(median(vals)))
            lines.append("| " + " | ".join(row) + " |")
    lines.append("")

    (out / "report.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    cli_acceptance = {k: v for k, v in acceptance.items() if k not in ("matched_pairs_raw",)}
    result = {
        "run_id": run_id,
        "out": str(out),
        "samples": len(records),
        "phase_records": len(phase_records),
        "acceptance": cli_acceptance,
    }
    print(json.dumps(result, indent=2))
    if not acceptance["pass"]:
        sys.exit(1)


if __name__ == "__main__":
    main()
