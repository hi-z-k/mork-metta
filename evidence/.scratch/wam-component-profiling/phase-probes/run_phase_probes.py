#!/usr/bin/env python3
"""Bounded init-vs-repeated-query probe for historical WAM, current WAM, and VM.

Design (tickets 08/09): measure whole-process native cost for (a) one initialized
process that evaluates one query and (b) one initialized process that evaluates N
distinct queries in sequence. The cold condition runs N fresh processes, one per
query. The batch condition runs one fresh process containing all N queries.

What this can support:
- Directly measured whole-process wall/CPU/RSS for cold-single and batch-N blocks.
- A descriptive algebraic residual (cold_sum - batch) / (N-1) as an estimate of
  per-process overhead under a linear model. This is NOT a measured phase.

What this cannot support:
- A claim that the residual is literally "initialization" or "query time" as
  isolated phases. Process startup, parsing, loading, evaluation, output, and
  teardown are not separately instrumented comparably across the frozen binaries.
- Any VM-vs-WAM phase-share comparison from these whole-process totals.

Memoization/identity guard: each query uses a distinct expression (+ i 0) with a
distinct expected answer i, so a cache keyed by expression or answer cannot make
queries identical; correctness requires each distinct answer.

Runs inside the parity container. Writes only under --out.
"""
import argparse, hashlib, json, os, selectors, signal, subprocess, sys, time
from datetime import datetime, timezone
from pathlib import Path

SCHEMA = 1
ROLES = ("historical_wam", "current_wam", "vm")
N = 10
QUERIES = list(range(1, N + 1))  # distinct queries: (+ i 0) => i

# Pinned provenance (same as baseline/multiquery v2).
EXPECTED_BINARY_SHA256 = {
    "historical_wam": "4f05d0d7eb260c08445ace3401fd2b0ee99fdcd18a8c2d3d99f704ee98906b5f",
    "current_wam": "4d67e7a8b7d95d1c40c0403fc3cb7292bfbab3d8c3c94c6e2fd10f59ab8d2177",
    "vm": "4d67e7a8b7d95d1c40c0403fc3cb7292bfbab3d8c3c94c6e2fd10f59ab8d2177",
}
EXPECTED_BINARY_SIZE = {
    "historical_wam": 271988848,
    "current_wam": 280430256,
    "vm": 280430256,
}
PINS = {
    "historical_app_revision": "f1207fcd5150d234ca38ba09b9928198e29b96cd",
    "historical_scryer_revision": "47f2c4e7cf9232137e2d43c7190c5504eb1a0045",
    "current_app_revision": "eec065fe5f473517fd6dd8c9466b2ebdcd11fac1",
    "wam_core_revision": "82d2901fbfd72a4cdb905237edfa822bfff82127",
    "mork_revision": "47694d1adf9ae5d7afc87a533b35b6f8f126e7b9",
}
IMAGE = "localhost/mork-parity@sha256:794a6fce4f471efeafdfa5a1408b145f628fa1d5ad00b84b1b9c7c7027d9487f"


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


def decode_utf8(data: bytes):
    try:
        return data.decode("utf-8"), True, 0
    except UnicodeDecodeError:
        text = data.decode("utf-8", errors="replace")
        return text, False, text.count("\ufffd")


def query_line(role: str, i: int) -> str:
    # WAM prints collapsed list [value]; VM prints bare value.
    return f"[{i}]" if role in ("historical_wam", "current_wam") else str(i)


def single_input(i: int) -> str:
    return f"!(+ {i} 0)\n"


def batch_input(ns):
    return "".join(single_input(i) for i in ns)


def expected_stdout(role: str, ns):
    return "".join(query_line(role, i) + "\n" for i in ns)


def role_argv(root: Path, role: str):
    hist = root / ".scratch/wam-timeout-fixes/implementation-pass/logs/history-a-binary"
    cur = root / ".scratch/wam-core/benchmark-63/bin/mork-metta"
    if role == "historical_wam":
        return [str(hist), "--wam"]
    if role == "current_wam":
        return [str(cur), "--wam"]
    if role == "vm":
        return [str(cur)]
    raise ValueError(role)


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


def _drain(proc, timeout_s, input_bytes):
    """Run proc to completion, capturing stdout/stderr with timeout; return (rc, sig, timed_out, killed_with, stdout, stderr, rusage)."""
    stdout_chunks = []
    stderr_chunks = []
    sel = selectors.DefaultSelector()
    assert proc.stdout is not None and proc.stderr is not None
    sel.register(proc.stdout, selectors.EVENT_READ, "out")
    sel.register(proc.stderr, selectors.EVENT_READ, "err")
    # stdin (unused when DEVNULL, but safe)
    if proc.stdin is not None:
        try:
            if input_bytes:
                proc.stdin.write(input_bytes)
            proc.stdin.close()
        except BrokenPipeError:
            try:
                proc.stdin.close()
            except Exception:
                pass
        proc.stdin = None
    timed_out = False
    killed_with = None
    deadline = time.monotonic() + timeout_s
    wait_status = None
    rusage = None

    def _try_reap():
        nonlocal wait_status, rusage
        if wait_status is not None:
            return True
        try:
            pid, ws, ru = os.wait4(proc.pid, os.WNOHANG)
        except ChildProcessError:
            return True
        if pid == 0:
            return False
        wait_status, rusage = ws, ru
        return True

    def _drain_ready():
        for key, _ in sel.select(timeout=0.05):
            try:
                data = os.read(key.fileobj.fileno(), 1 << 16)
            except OSError:
                data = b""
            if data:
                (stdout_chunks if key.data == "out" else stderr_chunks).append(data)
            else:
                try:
                    sel.unregister(key.fileobj)
                except Exception:
                    pass
                try:
                    key.fileobj.close()
                except Exception:
                    pass

    def _drain_all_remaining():
        for key in list(sel.get_map().values()):
            try:
                while True:
                    data = os.read(key.fileobj.fileno(), 1 << 16)
                    if not data:
                        break
                    (stdout_chunks if key.data == "out" else stderr_chunks).append(data)
            except OSError:
                pass
            try:
                sel.unregister(key.fileobj)
            except Exception:
                pass
            try:
                key.fileobj.close()
            except Exception:
                pass

    while True:
        _drain_ready()
        reaped = _try_reap()
        if reaped and not sel.get_map():
            break
        if not reaped and not sel.get_map():
            # pipes closed but not reaped yet
            pass
        if time.monotonic() > deadline and not timed_out:
            timed_out = True
            killed_with = "SIGTERM"
            try:
                os.kill(proc.pid, signal.SIGTERM)
            except Exception:
                pass
            grace = time.monotonic() + 5
            while time.monotonic() < grace:
                _drain_ready()
                if _try_reap():
                    break
                time.sleep(0.05)
            if wait_status is None:
                killed_with = "SIGKILL"
                try:
                    os.kill(proc.pid, signal.SIGKILL)
                except Exception:
                    pass
        if wait_status is not None and not sel.get_map():
            break
        if not sel.get_map() and wait_status is None:
            # wait for reap
            time.sleep(0.01)
    _drain_all_remaining()
    if wait_status is None:
        try:
            pid, wait_status, rusage = os.wait4(proc.pid, 0)
        except ChildProcessError:
            wait_status, rusage = 0, None

    if os.WIFEXITED(wait_status):
        returncode = os.WEXITSTATUS(wait_status)
        sig = None
    elif os.WIFSIGNALED(wait_status):
        sig = os.WTERMSIG(wait_status)
        returncode = -sig
    else:
        returncode = None
        sig = None
    return returncode, sig, timed_out, killed_with, b"".join(stdout_chunks), b"".join(stderr_chunks), rusage


def run_one(*, argv, input_path: str, timeout_s, raw_stdout: Path, raw_stderr: Path, env=None):
    ensure_dir(raw_stdout.parent)
    started = utc_now()
    t0 = time.monotonic()
    full_argv = list(argv) + [input_path]
    try:
        proc = subprocess.Popen(
            full_argv,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            env=env,
        )
    except Exception as e:
        ended = utc_now()
        wall_s = time.monotonic() - t0
        raw_stdout.write_bytes(b"")
        err = str(e).encode("utf-8", errors="replace")
        raw_stderr.write_bytes(err)
        return {
            "status": "launch_error", "launch_error": str(e),
            "argv": full_argv, "started_at_utc": started, "ended_at_utc": ended,
            "wall_s": wall_s, "timed_out": False, "killed_with": None,
            "returncode": None, "signal": None,
            "stdout_bytes_len": 0, "stderr_bytes_len": len(err),
            "cpu_user_s": None, "cpu_system_s": None, "cpu_total_s": None,
            "cpu_percent_of_wall": None,
            "peak_rss_kb": None, "minor_faults": None, "major_faults": None,
            "voluntary_ctx_switches": None, "involuntary_ctx_switches": None,
            "utf8_ok": True, "stdout_replacements": 0,
            "_stdout_bytes": b"", "_stderr_bytes": err,
        }
    returncode, sig, timed_out, killed_with, stdout_bytes, stderr_bytes, rusage = _drain(
        proc, timeout_s, b"")
    ended = utc_now()
    wall_s = time.monotonic() - t0
    raw_stdout.write_bytes(stdout_bytes)
    raw_stderr.write_bytes(stderr_bytes)
    cpu_user = rusage.ru_utime if rusage else None
    cpu_sys = rusage.ru_stime if rusage else None
    cpu_total = (cpu_user + cpu_sys) if (cpu_user is not None and cpu_sys is not None) else None
    peak_rss = rusage.ru_maxrss if rusage else None  # kB on Linux
    rec = {
        "status": "ok",
        "launch_error": None,
        "argv": full_argv,
        "started_at_utc": started,
        "ended_at_utc": ended,
        "wall_s": wall_s,
        "timed_out": timed_out,
        "killed_with": killed_with,
        "returncode": returncode,
        "signal": sig,
        "stdout_bytes_len": len(stdout_bytes),
        "stderr_bytes_len": len(stderr_bytes),
        "cpu_user_s": cpu_user,
        "cpu_system_s": cpu_sys,
        "cpu_total_s": cpu_total,
        "cpu_percent_of_wall": (100.0 * cpu_total / wall_s) if (cpu_total is not None and wall_s > 0) else None,
        "peak_rss_kb": peak_rss,
        "minor_faults": rusage.ru_minflt if rusage else None,
        "major_faults": rusage.ru_majflt if rusage else None,
        "voluntary_ctx_switches": rusage.ru_nvcsw if rusage else None,
        "involuntary_ctx_switches": rusage.ru_nivcsw if rusage else None,
        "_stdout_bytes": stdout_bytes,
        "_stderr_bytes": stderr_bytes,
    }
    return rec


def evaluate(rec, *, role, expected_ns):
    stdout_bytes = rec.pop("_stdout_bytes")
    stderr_bytes = rec.pop("_stderr_bytes")
    stdout_text, utf8_ok, repl = decode_utf8(stdout_bytes)
    _stderr_text, _stderr_utf8, _ = decode_utf8(stderr_bytes)
    rec["utf8_ok"] = utf8_ok
    rec["stdout_replacements"] = repl
    rec["stdout_sha256"] = sha256_bytes(stdout_bytes)
    rec["stderr_sha256"] = sha256_bytes(stderr_bytes)
    rec["expected_n"] = len(expected_ns)
    rec["expected_answers"] = list(expected_ns)
    rec["expected_stdout_sha256"] = sha256_bytes(expected_stdout(role, expected_ns).encode("utf-8"))
    rec["oracle_rule"] = (
        "exact UTF-8 stdout; per line WAM=[i] VM=i; N distinct queries in order; rc==0"
    )

    expected = expected_stdout(role, expected_ns)
    ok = (rec["status"] != "launch_error" and not rec["timed_out"] and rec["returncode"] == 0
          and utf8_ok and stdout_text == expected)
    rec["oracle_ok"] = ok
    if rec["status"] == "launch_error":
        pass
    elif rec["timed_out"]:
        rec["status"] = "timeout"
    elif rec["returncode"] != 0:
        rec["status"] = "nonzero_exit"
    elif not utf8_ok:
        rec["status"] = "non_utf8"
    elif not ok:
        rec["status"] = "wrong_answer"
    else:
        rec["status"] = "ok"
    # store decoded stdout for summary convenience (small)
    rec["stdout_text"] = stdout_text
    return rec


def rotated_roles(iteration: int):
    k = iteration % len(ROLES)
    return ROLES[k:] + ROLES[:k]


def summarize_samples(samples):
    # samples: list of per-process records (all ok or not) for measured iterations
    vals = [s for s in samples if s.get("wall_s") is not None]
    def stat(key):
        xs = [s[key] for s in vals if s.get(key) is not None]
        if not xs:
            return None
        xs_sorted = sorted(xs)
        m = xs_sorted[len(xs_sorted)//2] if len(xs_sorted) % 2 == 1 else (xs_sorted[len(xs_sorted)//2 - 1] + xs_sorted[len(xs_sorted)//2]) / 2
        return {"median": m, "min": min(xs), "max": max(xs), "mean": sum(xs)/len(xs), "n": len(xs)}
    return {
        "wall_s": stat("wall_s"),
        "cpu_total_s": stat("cpu_total_s"),
        "cpu_user_s": stat("cpu_user_s"),
        "cpu_system_s": stat("cpu_system_s"),
        "peak_rss_kb": stat("peak_rss_kb"),
        "n": len(samples),
        "n_ok": sum(1 for s in samples if s.get("status") == "ok"),
        "statuses": {k: sum(1 for s in samples if s.get("status") == k) for k in sorted(set(s.get("status") for s in samples))},
    }


def summarize_blocks(blocks):
    # blocks are aggregated per (role, condition, iteration)
    def stat(key):
        xs = [b[key] for b in blocks if b.get(key) is not None]
        if not xs:
            return None
        xs_sorted = sorted(xs)
        m = xs_sorted[len(xs_sorted)//2] if len(xs_sorted) % 2 == 1 else (xs_sorted[len(xs_sorted)//2 - 1] + xs_sorted[len(xs_sorted)//2]) / 2
        return {"median": m, "min": min(xs), "max": max(xs), "mean": sum(xs)/len(xs), "n": len(xs)}
    return {
        "wall_s": stat("wall_s"),
        "cpu_total_s": stat("cpu_total_s"),
        "peak_rss_kb_max": stat("peak_rss_kb_max"),
        "n": len(blocks),
        "n_all_ok": sum(1 for b in blocks if b.get("all_ok")),
    }


def verify_binaries(root: Path):
    problems = []
    info = {}
    for role in ROLES:
        argv = role_argv(root, role)
        p = Path(argv[0])
        exists = p.exists()
        size = p.stat().st_size if exists else None
        sha = sha256_file(p) if exists else None
        info[role] = {"path": str(p), "exists": exists, "size_bytes": size, "sha256": sha}
        if not exists:
            problems.append(f"{role}: missing {p}")
        elif sha != EXPECTED_BINARY_SHA256[role]:
            problems.append(f"{role}: sha256 {sha} != expected {EXPECTED_BINARY_SHA256[role]}")
        elif size != EXPECTED_BINARY_SIZE[role]:
            problems.append(f"{role}: size {size} != expected {EXPECTED_BINARY_SIZE[role]}")
    return info, problems


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", required=True, help="project root mounted at /project in container")
    ap.add_argument("--out", required=True, help="output dir (writable)")
    ap.add_argument("--image", default=IMAGE)
    ap.add_argument("--iterations", type=int, default=7, help="total iterations incl warmup (iteration 0)")
    ap.add_argument("--warmups", type=int, default=1)
    ap.add_argument("--timeout-cap", type=float, default=30.0)
    ap.add_argument("--affinity", default="0", help="recorded affinity (scheduling done by caller/taskset)")
    ap.add_argument("--selftest", action="store_true", help="run bounded selftest only")
    args = ap.parse_args()

    root = Path(args.root)
    out_base = Path(args.out)
    run_id = utc_stamp()
    run_dir = out_base / f"run-{run_id}"
    raw_dir = run_dir / "raw"
    ensure_dir(raw_dir)
    ensure_dir(run_dir / "inputs")

    # Write inputs (distinct queries, memoization-guarded by distinct expressions/answers)
    cold_inputs = {}
    for i in QUERIES:
        name = f"q{i:02d}_plus_{i}_0.metta"
        text = single_input(i)
        (run_dir / "inputs" / name).write_text(text, encoding="utf-8")
        cold_inputs[i] = {"name": name, "text": text, "sha256": sha256_bytes(text.encode("utf-8"))}
    batch_name = "batch_10_distinct.metta"
    batch_text = batch_input(QUERIES)
    (run_dir / "inputs" / batch_name).write_text(batch_text, encoding="utf-8")
    batch_input_meta = {"name": batch_name, "text": batch_text, "sha256": sha256_bytes(batch_text.encode("utf-8"))}

    oracle = {
        "schema": SCHEMA,
        "rule": "exact UTF-8 stdout; per-line WAM='[i]' VM='i'; rc==0; N distinct queries in order",
        "n": N,
        "queries": [{"i": i, "expr": f"!(+ {i} 0)", "expected_by_role": {r: query_line(r, i) for r in ROLES}} for i in QUERIES],
        "batch_expected_stdout_sha256_by_role": {r: sha256_bytes(expected_stdout(r, QUERIES).encode("utf-8")) for r in ROLES},
    }
    write_json(run_dir / "oracle.json", oracle)

    bin_info, bin_problems = verify_binaries(root)
    provenance = {
        "schema": SCHEMA,
        "run_id": run_id,
        "created_at_utc": utc_now(),
        "image": args.image,
        "pins": PINS,
        "expected_binary_sha256": EXPECTED_BINARY_SHA256,
        "expected_binary_size": EXPECTED_BINARY_SIZE,
        "binary_verification": bin_info,
        "binary_problems": bin_problems,
        "roles": {r: {"argv": role_argv(root, r)} for r in ROLES},
        "queries": QUERIES,
        "n": N,
        "conditions": {
            "cold_single": "N fresh processes, each runs one file containing one distinct query; block sum is N process costs (N startups + N queries + N teardowns).",
            "batch_n": "1 fresh process running one file containing N distinct queries in order (1 startup + N queries + 1 teardown).",
        },
        "interpretation_guard": (
            "Do NOT claim (cold_sum - batch) / (N-1) is a measured initialization phase. "
            "It is a descriptive algebraic residual under a linear model. Whole-process "
            "measurements include startup, parse/load, evaluation, output, and teardown; "
            "direct phase instrumentation is not comparable across the frozen binaries."
        ),
        "memoization_guard": "Each query is a distinct expression with a distinct expected answer; no repeated identical query.",
        "iterations_total": args.iterations,
        "warmups": args.warmups,
        "timeout_cap_s": args.timeout_cap,
        "affinity_requested": args.affinity,
        "cpu": cpu_info(),
        "cgroup": cgroup_info(),
        "loadavg_start": loadavg(),
        "meminfo_start": meminfo(),
        "hostname": read_text("/etc/hostname"),
        "uname": " ".join(os.uname()),
        "python": sys.version,
    }
    write_json(run_dir / "provenance.json", provenance)

    if bin_problems:
        write_json(run_dir / "ERROR.json", {"binary_problems": bin_problems})
        print("BINARY VERIFICATION FAILED", file=sys.stderr)
        for p in bin_problems:
            print(" -", p, file=sys.stderr)
        print(str(run_dir))
        return 2

    samples_path = run_dir / "samples.jsonl"
    blocks_path = run_dir / "blocks.jsonl"
    failures = []

    for iteration in range(args.iterations):
        roles = rotated_roles(iteration)
        is_warmup = iteration < args.warmups
        for role in roles:
            role_argv_list = role_argv(root, role)
            # condition: batch_n
            batch_rec = run_one(
                argv=role_argv_list,
                input_path=str(run_dir / "inputs" / batch_name),
                timeout_s=args.timeout_cap,
                raw_stdout=raw_dir / f"iter{iteration}-{role}-batch.stdout",
                raw_stderr=raw_dir / f"iter{iteration}-{role}-batch.stderr",
            )
            batch_rec = evaluate(batch_rec, role=role, expected_ns=QUERIES)
            batch_rec.update({
                "run_id": run_id, "iteration": iteration, "warmup": is_warmup,
                "role": role, "condition": "batch_n", "query_i": None,
                "input_name": batch_name, "input_sha256": batch_input_meta["sha256"],
            })
            append_jsonl(samples_path, batch_rec)
            if not is_warmup and batch_rec["status"] != "ok":
                failures.append({"iteration": iteration, "role": role, "condition": "batch_n", "status": batch_rec["status"]})

            # condition: cold_single (N processes)
            cold_samples = []
            for i in QUERIES:
                inp = cold_inputs[i]
                rec = run_one(
                    argv=role_argv_list,
                    input_path=str(run_dir / "inputs" / inp["name"]),
                    timeout_s=args.timeout_cap,
                    raw_stdout=raw_dir / f"iter{iteration}-{role}-cold-q{i:02d}.stdout",
                    raw_stderr=raw_dir / f"iter{iteration}-{role}-cold-q{i:02d}.stderr",
                )
                rec = evaluate(rec, role=role, expected_ns=[i])
                rec.update({
                    "run_id": run_id, "iteration": iteration, "warmup": is_warmup,
                    "role": role, "condition": "cold_single", "query_i": i,
                    "input_name": inp["name"], "input_sha256": inp["sha256"],
                })
                append_jsonl(samples_path, rec)
                cold_samples.append(rec)
                if not is_warmup and rec["status"] != "ok":
                    failures.append({"iteration": iteration, "role": role, "condition": "cold_single", "query_i": i, "status": rec["status"]})

            # block aggregate for cold_single
            block = {
                "run_id": run_id, "iteration": iteration, "warmup": is_warmup,
                "role": role, "condition": "cold_single", "n_processes": len(cold_samples),
                "wall_s": sum(s["wall_s"] for s in cold_samples),
                "cpu_user_s": sum(s["cpu_user_s"] for s in cold_samples if s["cpu_user_s"] is not None),
                "cpu_system_s": sum(s["cpu_system_s"] for s in cold_samples if s["cpu_system_s"] is not None),
                "cpu_total_s": sum(s["cpu_total_s"] for s in cold_samples if s["cpu_total_s"] is not None),
                "peak_rss_kb_max": max((s["peak_rss_kb"] for s in cold_samples if s["peak_rss_kb"] is not None), default=None),
                "all_ok": all(s["status"] == "ok" for s in cold_samples),
                "statuses": {k: sum(1 for s in cold_samples if s["status"] == k) for k in sorted(set(s["status"] for s in cold_samples))},
            }
            # cpu percent of block wall
            block["cpu_percent_of_wall"] = (100.0 * block["cpu_total_s"] / block["wall_s"]) if block["wall_s"] > 0 else None
            append_jsonl(blocks_path, block)

            # block record for batch (single process, but keep same shape)
            batch_block = {
                "run_id": run_id, "iteration": iteration, "warmup": is_warmup,
                "role": role, "condition": "batch_n", "n_processes": 1,
                "wall_s": batch_rec["wall_s"],
                "cpu_user_s": batch_rec["cpu_user_s"],
                "cpu_system_s": batch_rec["cpu_system_s"],
                "cpu_total_s": batch_rec["cpu_total_s"],
                "peak_rss_kb_max": batch_rec["peak_rss_kb"],
                "all_ok": batch_rec["status"] == "ok",
                "statuses": {batch_rec["status"]: 1},
                "cpu_percent_of_wall": batch_rec["cpu_percent_of_wall"],
            }
            append_jsonl(blocks_path, batch_block)

        # end iteration
        print(f"iteration {iteration}/{args.iterations - 1} {'(warmup)' if is_warmup else ''} done", flush=True)

    # Build summary
    all_samples = [json.loads(l) for l in samples_path.read_text().splitlines() if l.strip()]
    all_blocks = [json.loads(l) for l in blocks_path.read_text().splitlines() if l.strip()]
    measured_samples = [s for s in all_samples if not s.get("warmup")]
    measured_blocks = [b for b in all_blocks if not b.get("warmup")]

    summary = {
        "schema": SCHEMA,
        "run_id": run_id,
        "created_at_utc": utc_now(),
        "image": args.image,
        "n_queries": N,
        "queries": QUERIES,
        "iterations_total": args.iterations,
        "warmups": args.warmups,
        "measured_iterations": args.iterations - args.warmups,
        "timeout_cap_s": args.timeout_cap,
        "affinity_requested": args.affinity,
        "binary_verification": bin_info,
        "loadavg_end": loadavg(),
        "meminfo_end": meminfo(),
        "interpretation_guard": provenance["interpretation_guard"],
        "memoization_guard": provenance["memoization_guard"],
        "conditions": provenance["conditions"],
        "roles": {},
        "failures": failures,
        "overall": {
            "samples_total": len(all_samples),
            "samples_measured": len(measured_samples),
            "samples_ok": sum(1 for s in measured_samples if s["status"] == "ok"),
            "blocks_total": len(all_blocks),
            "blocks_measured": len(measured_blocks),
            "blocks_all_ok": sum(1 for b in measured_blocks if b["all_ok"]),
        },
    }

    for role in ROLES:
        role_summary = {"role": role}
        for cond in ("cold_single", "batch_n"):
            cond_blocks = [b for b in measured_blocks if b["role"] == role and b["condition"] == cond]
            cond_samples = [s for s in measured_samples if s["role"] == role and s["condition"] == cond]
            role_summary[cond] = {
                "block_summary": summarize_blocks(cond_blocks),
                "per_process_sample_summary": summarize_samples(cond_samples),
            }
        # Descriptive linear residual (NOT a measured phase)
        cold_blocks = [b for b in measured_blocks if b["role"] == role and b["condition"] == "cold_single" and b["all_ok"]]
        batch_blocks = [b for b in measured_blocks if b["role"] == role and b["condition"] == "batch_n" and b["all_ok"]]
        residuals = []
        # pair by iteration
        cold_by_iter = {b["iteration"]: b for b in cold_blocks}
        batch_by_iter = {b["iteration"]: b for b in batch_blocks}
        for it in sorted(set(cold_by_iter) & set(batch_by_iter)):
            c = cold_by_iter[it]
            b = batch_by_iter[it]
            # residual per process-overhead under linear model: (cold_sum - batch) / (N-1)
            # This attributes (N-1) process overheads to the difference; NOT a measured phase.
            overhead = (c["wall_s"] - b["wall_s"]) / (N - 1)
            per_query_marginal = (b["wall_s"] - overhead) / N  # derived, can be noisy/negative
            residuals.append({
                "iteration": it,
                "cold_sum_wall_s": c["wall_s"],
                "batch_wall_s": b["wall_s"],
                "algebraic_per_process_overhead_s": overhead,
                "algebraic_marginal_per_query_s": per_query_marginal,
                "note": "descriptive linear residual only; not a measured phase",
            })
        if residuals:
            overheads = [r["algebraic_per_process_overhead_s"] for r in residuals]
            marginals = [r["algebraic_marginal_per_query_s"] for r in residuals]
            def med(xs):
                xs = sorted(xs)
                return xs[len(xs)//2] if len(xs)%2==1 else (xs[len(xs)//2-1]+xs[len(xs)//2])/2
            role_summary["descriptive_linear_residual"] = {
                "note": (
                    "Algebraic residual under fixed-overhead + equal-marginal linear model. "
                    "NOT a measured initialization or query phase. Whole-process measurements "
                    "include startup/parse/load/eval/output/teardown; memoization guarded by "
                    "distinct queries but no internal phase timer exists comparably across binaries."
                ),
                "n_pairs": len(residuals),
                "per_process_overhead_s_median": med(overheads),
                "per_process_overhead_s_min": min(overheads),
                "per_process_overhead_s_max": max(overheads),
                "marginal_per_query_s_median": med(marginals),
                "marginal_per_query_s_min": min(marginals),
                "marginal_per_query_s_max": max(marginals),
                "pairs": residuals,
            }
        else:
            role_summary["descriptive_linear_residual"] = {"note": "no ok pairs", "n_pairs": 0}
        summary["roles"][role] = role_summary

    write_json(run_dir / "summary.json", summary)
    (out_base / "LATEST").write_text(run_id + "\n", encoding="utf-8")

    # Human-readable report
    lines = []
    lines.append(f"# Phase probe run {run_id}")
    lines.append("")
    lines.append(f"- created: {summary['created_at_utc']}")
    lines.append(f"- image: {args.image}")
    lines.append(f"- N distinct queries: {N} (`!(+ i 0)` for i=1..10, distinct answers)")
    lines.append(f"- iterations: {args.iterations} ({args.warmups} warmup, {args.iterations-args.warmups} measured)")
    lines.append(f"- timeout cap: {args.timeout_cap}s per process")
    lines.append(f"- affinity requested: {args.affinity}")
    lines.append("")
    lines.append("## Guardrails")
    lines.append("")
    lines.append("- Memoization guard: each query is a distinct expression with a distinct expected answer.")
    lines.append("- Correctness: exact UTF-8 stdout match per role (WAM `[i]`, VM `i`), rc==0.")
    lines.append("- **Not a measured phase:** cold/batch difference is a whole-process algebraic residual under a linear model; it includes startup/parse/load/eval/output/teardown and is not directly instrumented.")
    lines.append("- Direct comparable in-process phase instrumentation is not available across the frozen historical and current binaries.")
    lines.append("")
    lines.append("## Measured block medians (whole-process)")
    lines.append("")
    lines.append("| Role | Condition | Median wall s | Min..Max wall s | Median CPU s | Max peak RSS KB | ok/blocks |")
    lines.append("|---|---|---:|---:|---:|---:|---:|")
    for role in ROLES:
        for cond in ("cold_single", "batch_n"):
            bs = summary["roles"][role][cond]["block_summary"]
            w = bs["wall_s"]
            c = bs["cpu_total_s"]
            r = bs["peak_rss_kb_max"]
            wall = f"{w['median']:.4f}" if w else "n/a"
            wr = f"{w['min']:.4f}..{w['max']:.4f}" if w else "n/a"
            cpu = f"{c['median']:.4f}" if c else "n/a"
            rss = f"{r['median']:.0f}" if r else "n/a"
            lines.append(f"| {role} | {cond} | {wall} | {wr} | {cpu} | {rss} | {bs['n_all_ok']}/{bs['n']} |")
    lines.append("")
    lines.append("## Descriptive linear residual (NOT a measured phase)")
    lines.append("")
    lines.append("Model: `cold_sum = N*(overhead + marginal)` and `batch = overhead + N*marginal` => `overhead = (cold_sum - batch)/(N-1)`, `marginal = (batch-overhead)/N`. Descriptive only.")
    lines.append("")
    lines.append("| Role | Overhead median s (residual) | Overhead min..max | Marginal/query median s (residual) | Marginal min..max | pairs |")
    lines.append("|---|---:|---:|---:|---:|---:|")
    for role in ROLES:
        d = summary["roles"][role].get("descriptive_linear_residual", {})
        if d.get("n_pairs"):
            lines.append(f"| {role} | {d['per_process_overhead_s_median']:.4f} | {d['per_process_overhead_s_min']:.4f}..{d['per_process_overhead_s_max']:.4f} | {d['marginal_per_query_s_median']:.6f} | {d['marginal_per_query_s_min']:.6f}..{d['marginal_per_query_s_max']:.6f} | {d['n_pairs']} |")
        else:
            lines.append(f"| {role} | n/a | n/a | n/a | n/a | 0 |")
    lines.append("")
    lines.append("## Failures")
    lines.append("")
    if failures:
        for f in failures:
            lines.append(f"- {json.dumps(f, sort_keys=True)}")
    else:
        lines.append("- none")
    lines.append("")
    lines.append("## Artifacts")
    lines.append("")
    lines.append(f"- `{run_dir}/provenance.json`")
    lines.append(f"- `{run_dir}/oracle.json`")
    lines.append(f"- `{run_dir}/summary.json`")
    lines.append(f"- `{run_dir}/samples.jsonl`")
    lines.append(f"- `{run_dir}/blocks.jsonl`")
    lines.append(f"- `{run_dir}/inputs/`")
    lines.append(f"- `{run_dir}/raw/`")
    (run_dir / "REPORT.md").write_text("\n".join(lines) + "\n", encoding="utf-8")

    print(str(run_dir))
    return 0 if not failures else 2


if __name__ == "__main__":
    raise SystemExit(main())
