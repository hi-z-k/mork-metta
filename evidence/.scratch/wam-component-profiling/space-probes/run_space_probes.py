#!/usr/bin/env python3
"""Bounded three-role space probes: load/add unique facts + exact/broad/selective match.

Scope (ticket-driven, exploratory): whole-process native timing for three frozen
roles on deterministic space workloads. This measures complete process behavior
(load/parse/space insertion/query/output/teardown), NOT isolated space-engine
phase cost. Startup and integration confounds are explicit.

Design:
- Unique facts only. No duplicate facts inserted.
- Three shapes: exact (1 answer), selective (1% of facts), broad (10% of facts).
- Three sizes: 100, 1000, 10000 facts.
- Two load modes: file-loaded facts ("load" path) and add-atom ("add" path,
  small sizes only, confounded with eval overhead; reported separately).
- Oracle: independently derived from the generator (expected answer set + count).
  Comparison is order-normalized exact multiset equality plus count; raw output
  is preserved. Different output formatting/order across roles is expected and
  handled by normalization, not by weakening the answer check.
- Roles/binaries pinned by sha256 (same frozen binaries as other component probes).
- Balanced role rotation per iteration; warmup iteration discarded from medians.
- Per-sample wait4 rusage (wall/CPU/RSS/faults/ctx), raw stdout/stderr saved.

Runs inside the parity container. Writes only under --out.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import selectors
import signal
import statistics
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

SCHEMA = 1
ROLES = ("historical_wam", "current_wam", "vm")
SIZES = (100, 1000, 10000)
MOD_BROAD = 10   # 10% selectivity
MOD_SELECTIVE = 100  # 1% selectivity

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
DEFAULT_IMAGE = "localhost/mork-parity@sha256:794a6fce4f471efeafdfa5a1408b145f628fa1d5ad00b84b1b9c7c7027d9487f"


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
    return {"model": model, "logical_cpus": logical,
            "governor_cpu0": read_text("/sys/devices/system/cpu/cpu0/cpufreq/scaling_governor")}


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


# ---------- case generation (independent oracle) ----------

def _v(i: int) -> int:
    # Deterministic payload value; unique per i within any case.
    return (i * 7 + 3) % 100003


def make_load_exact(n: int) -> dict:
    k = n // 2 + 1
    facts = [f"(ek{i} {i} {_v(i)})" for i in range(1, n + 1)]
    # Use a per-size functor to avoid any cross-case space confusion (each run is a fresh process anyway,
    # but keep facts unambiguous). Actually use shared schema 'ek' is fine since fresh process.
    # Better use a single schema 'ek' and keep file self-contained.
    facts = [f"(ek {i} {_v(i)})" for i in range(1, n + 1)]
    query = f"!(collapse (match &self (ek {k} $v) $v))"
    expected = [str(_v(k))]
    return {
        "id": f"load_exact_n{n}",
        "mode": "load",
        "shape": "exact",
        "size": n,
        "query_kind": "exact_key",
        "input_text": "\n".join(facts) + "\n" + query + "\n",
        "expected_answers": expected,  # order-normalized comparison target
        "expected_count": len(expected),
        "expected_set_sorted": sorted(expected),
        "selectivity": f"1/{n}",
        "notes": "one exact key lookup; answer is the unique payload value for key K",
    }


def make_load_broad(n: int) -> dict:
    facts = [f"(bk {i} {i % MOD_BROAD})" for i in range(1, n + 1)]
    query = f"!(collapse (match &self (bk $i 0) $i))"
    expected = [str(i) for i in range(1, n + 1) if i % MOD_BROAD == 0]
    assert len(expected) == n // MOD_BROAD
    return {
        "id": f"load_broad_n{n}",
        "mode": "load",
        "shape": "broad",
        "size": n,
        "query_kind": "attribute_select_mod10",
        "input_text": "\n".join(facts) + "\n" + query + "\n",
        "expected_answers": expected,
        "expected_count": len(expected),
        "expected_set_sorted": sorted(expected, key=int),
        "selectivity": f"{len(expected)}/{n} (10%)",
        "notes": "select ids where i%10==0; unique ids only",
    }


def make_load_selective(n: int) -> dict:
    facts = [f"(sk {i} {i % MOD_SELECTIVE})" for i in range(1, n + 1)]
    query = f"!(collapse (match &self (sk $i 0) $i))"
    expected = [str(i) for i in range(1, n + 1) if i % MOD_SELECTIVE == 0]
    assert len(expected) == n // MOD_SELECTIVE
    return {
        "id": f"load_selective_n{n}",
        "mode": "load",
        "shape": "selective",
        "size": n,
        "query_kind": "attribute_select_mod100",
        "input_text": "\n".join(facts) + "\n" + query + "\n",
        "expected_answers": expected,
        "expected_count": len(expected),
        "expected_set_sorted": sorted(expected, key=int),
        "selectivity": f"{len(expected)}/{n} (1%)",
        "notes": "select ids where i%100==0; unique ids only",
    }


def make_add_exact(n: int) -> dict:
    # add-atom path: N add-atom evals + 1 collapse query. Confounded with eval overhead.
    k = n // 2 + 1
    lines = [f"!(add-atom &self (ak {i} {_v(i)}))" for i in range(1, n + 1)]
    lines.append(f"!(collapse (match &self (ak {k} $v) $v))")
    expected = [str(_v(k))]
    return {
        "id": f"add_exact_n{n}",
        "mode": "add_atom",
        "shape": "exact",
        "size": n,
        "query_kind": "exact_key_after_add_atom",
        "input_text": "\n".join(lines) + "\n",
        "expected_answers": expected,
        "expected_count": len(expected),
        "expected_set_sorted": sorted(expected),
        "selectivity": f"1/{n}",
        "notes": "N add-atom evaluations then one exact match; confounded with add-atom eval/print overhead",
        "prefix_line_count": n,  # N add-atom result lines before the collapse result
    }


def make_add_broad(n: int) -> dict:
    lines = [f"!(add-atom &self (abk {i} {i % MOD_BROAD}))" for i in range(1, n + 1)]
    lines.append(f"!(collapse (match &self (abk $i 0) $i))")
    expected = [str(i) for i in range(1, n + 1) if i % MOD_BROAD == 0]
    return {
        "id": f"add_broad_n{n}",
        "mode": "add_atom",
        "shape": "broad",
        "size": n,
        "query_kind": "attribute_select_mod10_after_add_atom",
        "input_text": "\n".join(lines) + "\n",
        "expected_answers": expected,
        "expected_count": len(expected),
        "expected_set_sorted": sorted(expected, key=int),
        "selectivity": f"{len(expected)}/{n} (10%)",
        "notes": "N add-atom evaluations then one broad match; confounded with add-atom eval/print overhead",
        "prefix_line_count": n,
    }


def all_cases() -> list[dict]:
    cases = []
    for n in SIZES:
        cases.append(make_load_exact(n))
        cases.append(make_load_selective(n))
        cases.append(make_load_broad(n))
    # small add-atom coverage (bounded)
    cases.append(make_add_exact(100))
    cases.append(make_add_broad(100))
    return cases


# ---------- output parsing / oracle ----------

def normalize_ws(s: str) -> str:
    return " ".join(s.replace("(", " ( ").replace(")", " ) ").replace("[", " [ ").replace("]", " ] ").split())


def parse_collapse_line(role: str, line: str) -> list[str]:
    """Parse a single collapse-result line into a list of answer tokens.

    WAM format:  [(a b c)]  or [()] meaning empty result () wrapped as [()].
    VM format:   (a b c)    or () meaning empty.
    Returns list of string tokens in observed order.
    """
    s = line.strip()
    if role in ("historical_wam", "current_wam"):
        # expect outer [...]
        if not (s.startswith("[") and s.endswith("]")):
            raise ValueError(f"WAM line not bracket-wrapped: {s!r}")
        inner = s[1:-1].strip()
    else:
        inner = s
    # inner is the collapse result: () or (a b c) or a single atom
    if inner == "()":
        return []
    if inner.startswith("(") and inner.endswith(")"):
        body = inner[1:-1].strip()
        if body == "":
            return []
        return body.split()
    # single-atom result (shouldn't happen for collapse, but be defensive)
    if inner == "":
        return []
    return [inner]


def check_case(role: str, case: dict, stdout_text: str) -> dict:
    lines = [l for l in stdout_text.splitlines() if l.strip() != ""]
    result = {
        "oracle_ok": False,
        "count_ok": False,
        "set_ok": False,
        "no_duplicates_ok": False,
        "prefix_ok": None,
        "observed_count": None,
        "observed_answers_sorted": None,
        "observed_answers_raw": None,
        "parse_error": None,
        "observed_line_count": len(lines),
    }
    try:
        prefix_n = case.get("prefix_line_count", 0)
        if prefix_n:
            # add-atom mode: N prefix lines + 1 collapse line
            if len(lines) != prefix_n + 1:
                result["parse_error"] = f"expected {prefix_n + 1} lines, got {len(lines)}"
                result["prefix_ok"] = False
                return result
            # light prefix check
            prefix = lines[:prefix_n]
            if role == "vm":
                prefix_ok = all(l.strip() == "true" for l in prefix)
            else:
                prefix_ok = all(l.strip() == "[()]" for l in prefix)
            result["prefix_ok"] = prefix_ok
            answer_line = lines[-1]
        else:
            if len(lines) != 1:
                result["parse_error"] = f"expected 1 line, got {len(lines)}"
                return result
            answer_line = lines[0]
            result["prefix_ok"] = True

        observed = parse_collapse_line(role, answer_line)
        result["observed_answers_raw"] = observed
        result["observed_count"] = len(observed)
        # count
        result["count_ok"] = len(observed) == case["expected_count"]
        # duplicates?
        result["no_duplicates_ok"] = len(observed) == len(set(observed))
        # normalized comparison (order-independent). Values are integer strings.
        def sort_key(x):
            try:
                return (0, int(x))
            except ValueError:
                return (1, x)
        observed_sorted = sorted(observed, key=sort_key)
        expected_sorted = sorted(case["expected_answers"], key=sort_key)
        result["observed_answers_sorted"] = observed_sorted
        result["set_ok"] = observed_sorted == expected_sorted
        result["oracle_ok"] = result["count_ok"] and result["set_ok"] and result["no_duplicates_ok"] and (result["prefix_ok"] is True)
        if not result["oracle_ok"]:
            # keep parse_error None but details are in fields
            pass
    except Exception as e:
        result["parse_error"] = f"{type(e).__name__}: {e}"
    return result


# ---------- process execution (modeled after phase-probes rusage-fixed harness) ----------

def _drain(proc, timeout_s, input_bytes):
    stdout_chunks = []
    stderr_chunks = []
    sel = selectors.DefaultSelector()
    assert proc.stdout is not None and proc.stderr is not None
    sel.register(proc.stdout, selectors.EVENT_READ, "out")
    sel.register(proc.stderr, selectors.EVENT_READ, "err")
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
        }
    returncode, sig, timed_out, killed_with, stdout_bytes, stderr_bytes, rusage = _drain(proc, timeout_s, b"")
    ended = utc_now()
    wall_s = time.monotonic() - t0
    raw_stdout.write_bytes(stdout_bytes)
    raw_stderr.write_bytes(stderr_bytes)
    cpu_user = rusage.ru_utime if rusage else None
    cpu_sys = rusage.ru_stime if rusage else None
    cpu_total = (cpu_user + cpu_sys) if (cpu_user is not None and cpu_sys is not None) else None
    peak_rss = rusage.ru_maxrss if rusage else None
    try:
        stdout_text = stdout_bytes.decode("utf-8")
        utf8_ok = True
        replacements = 0
    except UnicodeDecodeError:
        stdout_text = stdout_bytes.decode("utf-8", errors="replace")
        utf8_ok = False
        replacements = stdout_text.count("\ufffd")
    status = "ok"
    if timed_out:
        status = "timeout"
    elif returncode != 0:
        status = "nonzero_exit"
    return {
        "status": status, "launch_error": None,
        "argv": full_argv, "started_at_utc": started, "ended_at_utc": ended,
        "wall_s": wall_s, "timed_out": timed_out, "killed_with": killed_with,
        "returncode": returncode, "signal": sig,
        "stdout_bytes_len": len(stdout_bytes), "stderr_bytes_len": len(stderr_bytes),
        "cpu_user_s": cpu_user, "cpu_system_s": cpu_sys, "cpu_total_s": cpu_total,
        "cpu_percent_of_wall": (100.0 * cpu_total / wall_s) if (cpu_total is not None and wall_s > 0) else None,
        "peak_rss_kb": peak_rss,
        "minor_faults": rusage.ru_minflt if rusage else None,
        "major_faults": rusage.ru_majflt if rusage else None,
        "voluntary_ctx_switches": rusage.ru_nvcsw if rusage else None,
        "involuntary_ctx_switches": rusage.ru_nivcsw if rusage else None,
        "utf8_ok": utf8_ok, "stdout_replacements": replacements,
        "_stdout_text": stdout_text,
    }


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


def collect_provenance(root: Path, image: str | None, affinity: str):
    bins = {
        "historical_wam": root / ".scratch/wam-timeout-fixes/implementation-pass/logs/history-a-binary",
        "current_wam": root / ".scratch/wam-core/benchmark-63/bin/mork-metta",
        "vm": root / ".scratch/wam-core/benchmark-63/bin/mork-metta",
    }
    prov = {
        "schema": SCHEMA,
        "timestamp_utc": utc_now(),
        "image": image,
        "hostname": read_text("/etc/hostname"),
        "kernel": read_text("/proc/sys/kernel/osrelease"),
        "cpu": cpu_info(),
        "cgroup": cgroup_info(),
        "loadavg_start": loadavg(),
        "meminfo_start": meminfo(),
        "affinity": affinity,
        "pins": PINS,
        "binaries": {},
    }
    for role, path in bins.items():
        st = path.stat()
        prov["binaries"][role] = {
            "path": str(path),
            "size": st.st_size,
            "sha256": sha256_file(path),
            "mode": oct(st.st_mode & 0o777),
        }
        if st.st_size != EXPECTED_BINARY_SIZE[role]:
            raise SystemExit(f"binary size mismatch for {role}: {st.st_size} != {EXPECTED_BINARY_SIZE[role]}")
        if prov["binaries"][role]["sha256"] != EXPECTED_BINARY_SHA256[role]:
            raise SystemExit(f"binary sha256 mismatch for {role}")
    return prov


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--image", default=DEFAULT_IMAGE)
    ap.add_argument("--iterations", type=int, default=7, help="total iterations including warmup")
    ap.add_argument("--warmups", type=int, default=1)
    ap.add_argument("--timeout-cap", type=float, default=30.0)
    ap.add_argument("--affinity", default="0")
    ap.add_argument("--run-id", default=None)
    args = ap.parse_args()

    root = Path(args.root)
    out_root = Path(args.out)
    ensure_dir(out_root)
    run_id = args.run_id or f"run-{utc_stamp()}"
    run_dir = out_root / run_id
    run_dir.mkdir(parents=True, exist_ok=False)
    raw_dir = run_dir / "raw"
    ensure_dir(raw_dir)
    inputs_dir = run_dir / "inputs"
    ensure_dir(inputs_dir)

    cases = all_cases()
    # Write inputs and oracle manifest
    oracle = {
        "schema": SCHEMA,
        "kind": "independently-derived-exact-answer-count",
        "normalization": "order-normalized multiset equality + exact count + no-duplicates check; raw outputs preserved",
        "notes": [
            "Expected answers derived from deterministic generator parameters, not from any role output.",
            "Roles may differ in answer ordering and output formatting; oracle normalizes order for comparison and records raw lines.",
            "All facts are unique (no duplicate facts inserted). Expected answer sets contain no duplicates.",
            "add_atom cases include prefix add-atom output lines; oracle checks prefix count/shape and final collapse answer.",
        ],
        "cases": [],
    }
    input_map = {}
    for case in cases:
        inp_path = inputs_dir / f"{case['id']}.metta"
        inp_path.write_text(case["input_text"], encoding="utf-8")
        input_map[case["id"]] = inp_path
        oracle["cases"].append({
            "id": case["id"],
            "mode": case["mode"],
            "shape": case["shape"],
            "size": case["size"],
            "query_kind": case["query_kind"],
            "selectivity": case["selectivity"],
            "expected_count": case["expected_count"],
            "expected_answers_sorted": case["expected_set_sorted"],
            "input_sha256": sha256_file(inp_path),
            "input_bytes": len(case["input_text"].encode("utf-8")),
            "notes": case["notes"],
            "prefix_line_count": case.get("prefix_line_count", 0),
        })
    write_json(run_dir / "oracle.json", oracle)

    prov = collect_provenance(root, args.image, args.affinity)
    prov["run_id"] = run_id
    prov["run_dir"] = str(run_dir)
    prov["argv"] = sys.argv
    prov["iterations"] = args.iterations
    prov["warmups"] = args.warmups
    prov["timeout_cap_s"] = args.timeout_cap
    prov["roles_order_base"] = list(ROLES)
    prov["case_ids"] = [c["id"] for c in cases]
    prov["input_hashes"] = {cid: sha256_file(p) for cid, p in input_map.items()}
    write_json(run_dir / "provenance.json", prov)

    samples_path = run_dir / "samples.jsonl"
    blocks_path = run_dir / "blocks.jsonl"
    # truncate if somehow exists (should not)
    if samples_path.exists():
        samples_path.unlink()
    if blocks_path.exists():
        blocks_path.unlink()

    records = []
    blocks = []
    failures = []
    sample_index = 0
    started = time.monotonic()
    total = args.iterations * len(ROLES) * len(cases)
    print(f"RUN {run_id} cases={len(cases)} roles={len(ROLES)} iterations={args.iterations} warmups={args.warmups} total_samples={total}", flush=True)

    for iteration in range(args.iterations):
        warmup = iteration < args.warmups
        # balanced rotation
        shift = iteration % len(ROLES)
        rotated = list(ROLES)[shift:] + list(ROLES)[:shift]
        for role in rotated:
            block_samples = []
            for case in cases:
                inp = input_map[case["id"]]
                stem = f"{iteration:02d}_{role}_{case['id']}"
                stdout_path = raw_dir / f"{stem}.stdout"
                stderr_path = raw_dir / f"{stem}.stderr"
                rec = run_one(
                    argv=role_argv(root, role),
                    input_path=str(inp),
                    timeout_s=args.timeout_cap,
                    raw_stdout=stdout_path,
                    raw_stderr=stderr_path,
                )
                stdout_text = rec.pop("_stdout_text", "")
                # oracle check
                oracle_res = check_case(role, case, stdout_text)
                rec.update({
                    "schema": SCHEMA,
                    "run_id": run_id,
                    "sample_index": sample_index,
                    "iteration": iteration,
                    "warmup": warmup,
                    "role": role,
                    "case_id": case["id"],
                    "mode": case["mode"],
                    "shape": case["shape"],
                    "size": case["size"],
                    "input_path": str(inp),
                    "input_sha256": sha256_file(inp),
                    "expected_count": case["expected_count"],
                    "expected_answers_sorted": case["expected_set_sorted"],
                    "stdout_path": str(stdout_path.relative_to(run_dir)),
                    "stderr_path": str(stderr_path.relative_to(run_dir)),
                    "stdout_sha256": sha256_bytes(stdout_text.encode("utf-8", errors="replace")),
                })
                rec.update(oracle_res)
                if rec["status"] == "ok" and not rec["oracle_ok"]:
                    rec["status"] = "oracle_fail"
                if rec["status"] != "ok":
                    failures.append({k: rec[k] for k in ("sample_index","iteration","warmup","role","case_id","status","returncode","timed_out","parse_error","count_ok","set_ok")})
                append_jsonl(samples_path, rec)
                records.append(rec)
                block_samples.append(rec)
                print(f"[{sample_index:03d}/{total}] it={iteration}{' warmup' if warmup else ''} {role} {case['id']} {rec['status']} wall={rec['wall_s']:.4f}s cpu={rec.get('cpu_total_s')} rss={rec.get('peak_rss_kb')}", flush=True)
                sample_index += 1
            block = {
                "iteration": iteration,
                "warmup": warmup,
                "role": role,
                "case_ids": [c["id"] for c in cases],
                "sample_indices": [s["sample_index"] for s in block_samples],
                "wall_s_sum": sum(s["wall_s"] for s in block_samples),
                "cpu_s_sum": sum((s.get("cpu_total_s") or 0.0) for s in block_samples),
                "peak_rss_kb_max": max((s.get("peak_rss_kb") or 0) for s in block_samples),
                "correct": all(s["status"] == "ok" for s in block_samples),
                "status_counts": {st: sum(1 for s in block_samples if s["status"] == st) for st in sorted({s["status"] for s in block_samples})},
            }
            append_jsonl(blocks_path, block)
            blocks.append(block)
            print(f"BLOCK it={iteration} {role} wall_sum={block['wall_s_sum']:.4f}s correct={block['correct']} statuses={block['status_counts']}", flush=True)

    elapsed = time.monotonic() - started
    measured = [r for r in records if not r["warmup"]]
    measured_blocks = [b for b in blocks if not b["warmup"]]
    # per-case/role summary
    per_case_role = {}
    for role in ROLES:
        for case in cases:
            rs = [r for r in measured if r["role"] == role and r["case_id"] == case["id"]]
            if not rs:
                continue
            ok = [r for r in rs if r["status"] == "ok"]
            per_case_role[f"{role}::{case['id']}"] = {
                "role": role, "case_id": case["id"], "mode": case["mode"], "shape": case["shape"], "size": case["size"],
                "n": len(rs), "n_ok": len(ok),
                "n_oracle_fail": sum(1 for r in rs if r["status"] == "oracle_fail"),
                "n_timeout": sum(1 for r in rs if r["status"] == "timeout"),
                "median_wall_s": statistics.median([r["wall_s"] for r in rs]),
                "min_wall_s": min(r["wall_s"] for r in rs),
                "max_wall_s": max(r["wall_s"] for r in rs),
                "median_cpu_s": statistics.median([r["cpu_total_s"] for r in rs if r.get("cpu_total_s") is not None]) if any(r.get("cpu_total_s") is not None for r in rs) else None,
                "median_peak_rss_kb": statistics.median([r["peak_rss_kb"] for r in rs if r.get("peak_rss_kb") is not None]) if any(r.get("peak_rss_kb") is not None for r in rs) else None,
                "all_oracle_ok": all(r.get("oracle_ok") for r in rs),
                "all_counts_ok": all(r.get("count_ok") for r in rs),
                "all_sets_ok": all(r.get("set_ok") for r in rs),
                "observed_orders": [" ".join(r.get("observed_answers_raw") or []) for r in ok[:2]],
            }

    summary = {
        "schema": SCHEMA,
        "run_id": run_id,
        "timestamp_utc": utc_now(),
        "elapsed_s": elapsed,
        "image": args.image,
        "affinity": args.affinity,
        "iterations": args.iterations,
        "warmups": args.warmups,
        "timeout_cap_s": args.timeout_cap,
        "total_samples": len(records),
        "measured_samples": len(measured),
        "warmup_samples": len(records) - len(measured),
        "total_blocks": len(blocks),
        "measured_blocks": len(measured_blocks),
        "correct_blocks": sum(1 for b in measured_blocks if b["correct"]),
        "failures": failures,
        "loadavg_end": loadavg(),
        "meminfo_end": meminfo(),
        "per_case_role": per_case_role,
    }
    write_json(run_dir / "summary.json", summary)
    print(f"DONE run_id={run_id} measured={len(measured)} failures={len(failures)} correct_blocks={summary['correct_blocks']}/{len(measured_blocks)} elapsed_s={elapsed:.1f}", flush=True)
    if failures:
        # print first few
        for f in failures[:10]:
            print(f"FAIL {f}", flush=True)
    return 0 if not failures else 2


if __name__ == "__main__":
    raise SystemExit(main())
