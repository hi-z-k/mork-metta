#!/usr/bin/env python3
"""Bounded three-role arithmetic/dispatch scaling probes.

Design (tickets 08/09): whole-process native timing for historical WAM, current
WAM, and VM on deterministic arithmetic and dispatch workloads with
independently derived exact oracles.

What this measures: complete process cost (startup, parse/load, evaluation,
output formatting, teardown) for one input file containing N distinct queries.
NOT isolated arithmetic/dispatch phase cost.

Guards:
- Distinct inputs per query (i varies) to avoid identical-query caching elision.
- Exact integer oracles computed independently in Python.
- Small-integer and big-integer paths included where all roles agree.
- Mismatched/unsupported candidates recorded explicitly; no speed claim for them.
- Balanced role rotation per iteration; warmup discarded from summaries.
- Raw stdout/stderr + sha256 preserved per sample.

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
import tempfile
import time
from datetime import datetime, timezone
from pathlib import Path

SCHEMA = 1
ROLES = ("historical_wam", "current_wam", "vm")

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

# Big integer constant: 35 digits, exercises big-int path while keeping outputs small-ish.
BIG = 10**34 + 7  # 10000000000000000000000000000000007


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


def line_for(role: str, value: str) -> str:
    # WAM prints collapsed list [value]; VM prints bare value.
    return f"[{value}]" if role in ("historical_wam", "current_wam") else value


# ---------- case generation (independent oracle) ----------

def make_small_add(n: int) -> dict:
    # Distinct inputs: (+ i 1000), i=1..n => distinct answers 1001..1000+n
    lines = [f"!(+ {i} 1000)" for i in range(1, n + 1)]
    answers = [str(i + 1000) for i in range(1, n + 1)]
    return {
        "id": f"arith_small_add_n{n}",
        "kind": "arithmetic",
        "path": "small_integer_add",
        "op": "+",
        "n": n,
        "input_text": "\n".join(lines) + "\n",
        "expected_answers": answers,
        "notes": "distinct small-int additions; i varies 1..n, constant addend 1000",
    }


def make_small_mul(n: int) -> dict:
    lines = [f"!(* {i} 7)" for i in range(1, n + 1)]
    answers = [str(i * 7) for i in range(1, n + 1)]
    return {
        "id": f"arith_small_mul_n{n}",
        "kind": "arithmetic",
        "path": "small_integer_mul",
        "op": "*",
        "n": n,
        "input_text": "\n".join(lines) + "\n",
        "expected_answers": answers,
        "notes": "distinct small-int multiplications; i varies 1..n, constant factor 7",
    }


def make_big_add(n: int) -> dict:
    # BIG is 35-digit; i is small. Result stays big integer. Distinct inputs/answers.
    lines = [f"!(+ {BIG} {i})" for i in range(1, n + 1)]
    answers = [str(BIG + i) for i in range(1, n + 1)]
    return {
        "id": f"arith_big_add_n{n}",
        "kind": "arithmetic",
        "path": "big_integer_add",
        "op": "+",
        "n": n,
        "input_text": "\n".join(lines) + "\n",
        "expected_answers": answers,
        "notes": f"distinct big-int additions; BIG=10^34+7 (35 digits), i varies 1..n",
    }


def make_dispatch_inc(n: int) -> dict:
    # User-defined single-step dispatch + arithmetic. Distinct inputs.
    lines = ["(= (inc $x) (+ $x 1))"]
    lines += [f"!(inc {i})" for i in range(1, n + 1)]
    answers = [str(i + 1) for i in range(1, n + 1)]
    return {
        "id": f"dispatch_inc_n{n}",
        "kind": "dispatch",
        "path": "rule_dispatch_plus_add",
        "op": "user-rule/inc",
        "n": n,
        "input_text": "\n".join(lines) + "\n",
        "expected_answers": answers,
        "notes": "one user rule (inc x = x+1) then n distinct dispatch calls; exercises rule dispatch + add",
    }


def make_cases() -> list[dict]:
    cases = []
    for n in (10, 100, 1000, 10000):
        cases.append(make_small_add(n))
    for n in (10, 100, 1000):
        cases.append(make_small_mul(n))
    for n in (10, 100, 1000):
        cases.append(make_big_add(n))
    for n in (10, 100, 1000):
        cases.append(make_dispatch_inc(n))
    return cases


# A representation-mismatched case recorded separately (not speed-comparable).
MISMATCHED_CASE = {
    "id": "repr_mismatch_bool_lt",
    "kind": "arithmetic",
    "path": "boolean_comparison",
    "input_text": "!(< 1 2)\n",
    "expected_semantic": "true",
    "observed": {
        "historical_wam": "[True]",
        "current_wam": "[True]",
        "vm": "true",
    },
    "status": "representation_mismatch",
    "notes": "Boolean literal casing differs (WAM True vs VM true); semantically equivalent but not strict-string comparable. Excluded from speed claims.",
}

# ---------- execution ----------

def _drain(proc: subprocess.Popen, timeout_s: float, stdin_bytes: bytes | None):
    stdout_chunks: list[bytes] = []
    stderr_chunks: list[bytes] = []
    sel = selectors.DefaultSelector()
    assert proc.stdout is not None and proc.stderr is not None
    sel.register(proc.stdout, selectors.EVENT_READ, "out")
    sel.register(proc.stderr, selectors.EVENT_READ, "err")
    timed_out = False
    killed_with = None
    start = time.monotonic()
    deadline = start + timeout_s
    # Hard bound: never wait forever if descendants keep pipes open.
    hard_deadline = start + timeout_s + 3.0
    pipe_drain_deadline = None  # set when child reaped
    if proc.stdin is not None:
        try:
            proc.stdin.close()
        except Exception:
            pass
        proc.stdin = None

    wait_status = None
    rusage = None
    incomplete_capture = False

    def _try_reap():
        nonlocal wait_status, rusage
        if wait_status is not None:
            return True
        try:
            pid, ws, ru = os.wait4(proc.pid, os.WNOHANG)
        except ChildProcessError:
            wait_status = -1
            return True
        if pid == 0:
            return False
        wait_status, rusage = ws, ru
        return True

    def _drain_ready(timeout=0.0):
        for key, _ in sel.select(timeout=timeout):
            try:
                data = os.read(key.fileobj.fileno(), 65536)
            except OSError:
                data = b""
            if not data:
                try:
                    sel.unregister(key.fileobj)
                except Exception:
                    pass
                try:
                    key.fileobj.close()
                except Exception:
                    pass
                continue
            (stdout_chunks if key.data == "out" else stderr_chunks).append(data)

    while True:
        _drain_ready(0.0)
        reaped = _try_reap()
        if reaped and pipe_drain_deadline is None:
            pipe_drain_deadline = time.monotonic() + 1.0
        if reaped and not sel.get_map():
            _drain_ready(0.0)
            break
        # If pipes still open but we've passed the post-reap drain window, mark incomplete and stop.
        if reaped and pipe_drain_deadline is not None and time.monotonic() >= pipe_drain_deadline and sel.get_map():
            incomplete_capture = True
            try:
                os.killpg(proc.pid, signal.SIGKILL)
            except Exception:
                pass
            break
        if not timed_out and time.monotonic() >= deadline:
            timed_out = True
            try:
                os.killpg(proc.pid, signal.SIGTERM)
                killed_with = "SIGTERM"
            except Exception:
                try:
                    proc.kill()
                    killed_with = "SIGKILL"
                except Exception:
                    pass
            grace_deadline = time.monotonic() + 2.0
            while time.monotonic() < grace_deadline:
                _drain_ready(0.0)
                if _try_reap():
                    break
                time.sleep(0.05)
            if wait_status is None:
                try:
                    os.killpg(proc.pid, signal.SIGKILL)
                    killed_with = "SIGKILL"
                except Exception:
                    try:
                        proc.kill()
                        killed_with = "SIGKILL"
                    except Exception:
                        pass
                while not _try_reap() and time.monotonic() < (start + timeout_s + 2.0):
                    _drain_ready(0.05)
            if pipe_drain_deadline is None:
                pipe_drain_deadline = time.monotonic() + 1.0
        # Global hard bound
        if time.monotonic() >= hard_deadline:
            incomplete_capture = True
            try:
                os.killpg(proc.pid, signal.SIGKILL)
            except Exception:
                pass
            break
        if not sel.get_map() and reaped:
            break
        time.sleep(0.01)

    # final drain attempt (bounded already by loop exit)
    _drain_ready(0.0)
    if wait_status is None:
        try:
            _, wait_status, rusage = os.wait4(proc.pid, 0)
        except ChildProcessError:
            pass

    for key in list(sel.get_map().values()):
        try:
            sel.unregister(key.fileobj)
        except Exception:
            pass
        try:
            key.fileobj.close()
        except Exception:
            pass
        incomplete_capture = True  # could not confirm close in time

    rc = None
    if wait_status is not None and wait_status != -1:
        if os.WIFEXITED(wait_status):
            rc = os.WEXITSTATUS(wait_status)
        elif os.WIFSIGNALED(wait_status):
            rc = -os.WTERMSIG(wait_status)
    stdout = b"".join(stdout_chunks)
    stderr = b"".join(stderr_chunks)
    return rc, timed_out, killed_with, stdout, stderr, rusage, (time.monotonic() - start), incomplete_capture


def _strict_utf8(b: bytes) -> tuple[bool, str]:
    """Validate UTF-8 strictly from bytes.

    Returns (ok, text). On invalid UTF-8, returns (False, replacement-decoded
    text) so callers can retain diagnostics without crashing.
    """
    try:
        return True, b.decode("utf-8")
    except UnicodeDecodeError:
        return False, b.decode("utf-8", errors="replace")


def run_one(role: str, argv: list[str], input_path: Path, timeout_s: float, env: dict[str, str]) -> dict:
    t0 = time.monotonic()
    proc = subprocess.Popen(
        argv + [str(input_path)],
        stdin=subprocess.DEVNULL,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        env=env,
        start_new_session=True,
    )
    rc, timed_out, killed_with, stdout, stderr, rusage, drain_elapsed, incomplete_capture = _drain(proc, timeout_s, None)
    wall_s = time.monotonic() - t0
    ru = {}
    if rusage is not None:
        ru = {
            "user_s": rusage.ru_utime,
            "sys_s": rusage.ru_stime,
            "cpu_s": rusage.ru_utime + rusage.ru_stime,
            "max_rss_kb": rusage.ru_maxrss,
            "minor_faults": rusage.ru_minflt,
            "major_faults": rusage.ru_majflt,
            "voluntary_ctx_switches": rusage.ru_nvcsw,
            "involuntary_ctx_switches": rusage.ru_nivcsw,
        }
    stdout_utf8_ok, stdout_text = _strict_utf8(stdout)
    stderr_utf8_ok, stderr_text = _strict_utf8(stderr)
    return {
        "argv": argv + [str(input_path)],
        "returncode": rc,
        "timed_out": timed_out,
        "killed_with": killed_with,
        "incomplete_capture": bool(incomplete_capture),
        "wall_s": wall_s,
        "stdout_bytes_len": len(stdout),
        "stderr_bytes_len": len(stderr),
        "stdout_bytes": stdout,
        "stderr_bytes": stderr,
        "stdout_sha256": sha256_bytes(stdout),
        "stderr_sha256": sha256_bytes(stderr),
        "stdout_utf8_ok": stdout_utf8_ok,
        "stderr_utf8_ok": stderr_utf8_ok,
        "stdout_text": stdout_text,
        "stderr_text": stderr_text,
        "rusage": ru,
    }


def expected_stdout(role: str, answers: list[str]) -> str:
    return "".join(line_for(role, a) + "\n" for a in answers)


def role_argv(root: Path, role: str) -> list[str]:
    hist = root / ".scratch/wam-timeout-fixes/implementation-pass/logs/history-a-binary"
    cur = root / ".scratch/wam-core/benchmark-63/bin/mork-metta"
    if role == "historical_wam":
        return [str(hist), "--wam"]
    if role == "current_wam":
        return [str(cur), "--wam"]
    if role == "vm":
        return [str(cur)]
    raise ValueError(role)


def verify(result: dict, role: str, case: dict) -> dict:
    expected = expected_stdout(role, case["expected_answers"])
    utf8_ok = bool(result.get("stdout_utf8_ok"))
    stderr_utf8_ok = bool(result.get("stderr_utf8_ok"))
    incomplete = bool(result.get("incomplete_capture"))
    actual = result.get("stdout_text", "") if utf8_ok else result.get("stdout_text", "")
    stdout_match = (actual == expected) if utf8_ok else False
    actual_lines = actual.splitlines()
    expected_lines = expected.splitlines()
    first_mismatch = next(
        (i for i, (a, e) in enumerate(zip(actual_lines, expected_lines)) if a != e),
        None if len(actual_lines) == len(expected_lines) else min(len(actual_lines), len(expected_lines)),
    )
    oracle_match = (
        stdout_match
        and result.get("returncode") == 0
        and not result.get("timed_out", False)
        and utf8_ok
        and stderr_utf8_ok
        and not incomplete
    )
    return {
        "oracle_match": oracle_match,
        "stdout_exact_match": stdout_match,
        "returncode_zero": result.get("returncode") == 0,
        "utf8_ok": utf8_ok,
        "stderr_utf8_ok": stderr_utf8_ok,
        "incomplete_capture": incomplete,
        "expected_line_count": len(expected_lines),
        "actual_line_count": len(actual_lines),
        "first_mismatch_index": first_mismatch,
        "expected_sha256": sha256_bytes(expected.encode("utf-8")),
    }


def summarize(samples: list[dict]) -> dict:
    # group by (role, case_id, is_warmup)
    groups: dict[tuple, list[dict]] = {}
    for s in samples:
        k = (s["role"], s["case_id"], s["warmup"])
        groups.setdefault(k, []).append(s)
    out = []
    for (role, case_id, warmup), rows in sorted(groups.items()):
        walls = [r["wall_s"] for r in rows]
        cpus = [r["rusage"].get("cpu_s") for r in rows if r.get("rusage")]
        rss = [r["rusage"].get("max_rss_kb") for r in rows if r.get("rusage")]
        ok = [r for r in rows if r["oracle_match"]]
        def med(xs):
            return statistics.median(xs) if xs else None
        out.append({
            "role": role, "case_id": case_id, "warmup": warmup,
            "n": len(rows), "ok_n": len(ok),
            "wall_median_s": med(walls),
            "wall_min_s": min(walls) if walls else None,
            "wall_max_s": max(walls) if walls else None,
            "cpu_median_s": med(cpus) if cpus else None,
            "max_rss_median_kb": med(rss) if rss else None,
        })
    return {"groups": out}


def synthetic_self_tests() -> None:
    """Focused local self-tests (no real binaries / no heavy benchmarks)."""
    # Valid UTF-8
    good = b"hello\n"
    ok, text = _strict_utf8(good)
    assert ok is True
    assert text == "hello\n"
    assert sha256_bytes(good) == hashlib.sha256(good).hexdigest()

    # Invalid UTF-8: strict validation fails but bytes/hash are retained.
    bad = b"ok\n\xff\xfe\n"
    ok, text = _strict_utf8(bad)
    assert ok is False
    assert "\ufffd" in text  # replacement diagnostic only; original bytes remain authoritative
    assert sha256_bytes(bad) == hashlib.sha256(bad).hexdigest()

    # Synthetic child process cases (valid UTF-8, invalid UTF-8, timeout).
    with tempfile.TemporaryDirectory() as td:
        inp = Path(td) / "input.metta"
        inp.write_text("!(+ 1 2)\n", encoding="utf-8")
        env = os.environ.copy()

        # Valid UTF-8 child.
        valid = run_one(
            "vm",
            [sys.executable, "-c", "import sys; sys.stdout.buffer.write(b'[3]\\n')"],
            inp,
            timeout_s=5.0,
            env=env,
        )
        assert valid["stdout_utf8_ok"] is True
        assert valid["stderr_utf8_ok"] is True
        assert valid["incomplete_capture"] is False
        assert valid["stdout_bytes"] == b"[3]\n"
        assert valid["stdout_sha256"] == sha256_bytes(b"[3]\n")
        vcase = {"id": "synthetic_valid", "expected_answers": ["3"]}
        vver = verify(valid, "historical_wam", vcase)
        assert vver["oracle_match"] is True
        assert vver["utf8_ok"] is True

        # Invalid UTF-8 on stdout: failed, retain bytes/hash.
        bad_bytes = b"[3]\n\xff\xfe"
        invalid = run_one(
            "vm",
            [sys.executable, "-c", "import sys; sys.stdout.buffer.write(b'[3]\\n\\xff\\xfe')"],
            inp,
            timeout_s=5.0,
            env=env,
        )
        assert invalid["stdout_utf8_ok"] is False
        assert invalid["stdout_bytes"] == bad_bytes
        assert invalid["stdout_sha256"] == sha256_bytes(bad_bytes)
        iver = verify(invalid, "historical_wam", {"id": "synthetic_invalid_utf8", "expected_answers": ["3"]})
        assert iver["oracle_match"] is False
        assert iver["stdout_exact_match"] is False
        assert iver["utf8_ok"] is False

        # Invalid UTF-8 on stderr: failed (treat invalid UTF-8 on either as failed), retain bytes.
        bad_stderr = b"diag\xff\n"
        bad_stderr_child = (
            "import sys; "
            "sys.stdout.buffer.write(b'[3]\\n'); "
            "sys.stderr.buffer.write(b'diag\\xff\\n')"
        )
        invalid_stderr = run_one(
            "vm",
            [sys.executable, "-c", bad_stderr_child],
            inp,
            timeout_s=5.0,
            env=env,
        )
        assert invalid_stderr["stdout_utf8_ok"] is True
        assert invalid_stderr["stderr_utf8_ok"] is False
        assert invalid_stderr["stderr_bytes"] == bad_stderr
        isver = verify(invalid_stderr, "historical_wam", {"id": "synthetic_invalid_stderr", "expected_answers": ["3"]})
        assert isver["oracle_match"] is False

        # Partial multibyte: e.g. incomplete UTF-8 sequence written to stdout => failed, bytes preserved.
        partial_mb = b"[3]\n\xe2\x82"  # truncated euro sign prefix
        partial_child = "import sys; sys.stdout.buffer.write(b'[3]\\n\\xe2\\x82')"
        partial = run_one(
            "vm",
            [sys.executable, "-c", partial_child],
            inp,
            timeout_s=5.0,
            env=env,
        )
        assert partial["stdout_utf8_ok"] is False
        assert partial["stdout_bytes"] == partial_mb
        assert partial["stdout_sha256"] == sha256_bytes(partial_mb)
        pver = verify(partial, "historical_wam", {"id": "synthetic_partial_mb", "expected_answers": ["3"]})
        assert pver["oracle_match"] is False

        # Timeout synthetic child: must be classified as timed out/failed without crashing.
        timeout = run_one(
            "vm",
            [sys.executable, "-c", "import time; time.sleep(10)"],
            inp,
            timeout_s=0.2,
            env=env,
        )
        assert timeout["timed_out"] is True
        assert timeout["returncode"] != 0
        tver = verify(timeout, "vm", {"id": "synthetic_timeout", "expected_answers": ["never"]})
        assert tver["oracle_match"] is False

        # Escaped process-group pipe holder: child spawns a descendant that keeps pipes open, child exits quickly.
        # run_one must return boundedly (incomplete_capture True) and mark failed; test cleans up child group.
        holder_child = (
            "import subprocess, sys, time\n"
            "# hold pipes open in same process group\n"
            "subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(30)'], "
            "stdout=sys.stdout, stderr=sys.stderr)\n"
            "sys.stdout.buffer.write(b'[3]\\n')\n"
            "sys.stdout.buffer.flush()\n"
            "sys.exit(0)\n"
        )
        held = run_one(
            "vm",
            [sys.executable, "-c", holder_child],
            inp,
            timeout_s=2.0,
            env=env,
        )
        assert held["incomplete_capture"] is True
        # partial bytes retained
        assert b"[3]\n" in held["stdout_bytes"]
        hver = verify(held, "historical_wam", {"id": "synthetic_held", "expected_answers": ["3"]})
        assert hver["oracle_match"] is False

    # Oracle/case generation internal checks.
    cases = make_cases()
    assert len(cases) == 13
    for c in cases:
        exp = expected_stdout("vm", c["expected_answers"])
        assert len(exp.splitlines()) == c["n"]
        assert expected_stdout("historical_wam", c["expected_answers"]).startswith("[")

    print("self-test: focused synthetic UTF-8/timeout checks passed")
    print(f"self-test: oracle internal checks passed (cases={len(cases)})")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=False, help="Output directory (inside container or host-mounted path)")
    ap.add_argument("--root", default="/project", help="Repo root as seen inside runtime")
    ap.add_argument("--iterations", type=int, default=6, help="Total iterations including warmup (iteration 0 = warmup)")
    ap.add_argument("--warmups", type=int, default=1)
    ap.add_argument("--timeout", type=float, default=120.0)
    ap.add_argument("--affinity", default="0", help="Recorded taskset affinity (informational unless caller applies it)")
    ap.add_argument("--image", default=DEFAULT_IMAGE)
    ap.add_argument("--self-test", action="store_true")
    args = ap.parse_args()

    if args.self_test:
        synthetic_self_tests()
        # Binary verification is environment-specific; report when unavailable.
        root = Path(args.root)
        missing = []
        for role in ROLES:
            argv = role_argv(root, role)
            p = Path(argv[0])
            if not p.exists():
                missing.append(f"{role}:{p}")
        if missing:
            print("self-test: binary verification skipped (binaries not present): " + ", ".join(missing))
        else:
            for role in ROLES:
                argv = role_argv(root, role)
                info = {
                    "sha256": sha256_file(Path(argv[0])),
                    "size": Path(argv[0]).stat().st_size,
                }
                assert info["sha256"] == EXPECTED_BINARY_SHA256[role], (role, info["sha256"])
                assert info["size"] == EXPECTED_BINARY_SIZE[role], (role, info["size"])
            print(f"self-test: binary verification passed ({len(ROLES)} roles)")
        return

    if not args.out:
        ap.error("--out is required unless --self-test is used")

    root = Path(args.root)
    out = Path(args.out)
    raw = out / "raw"
    inputs_dir = out / "inputs"
    ensure_dir(raw)
    ensure_dir(inputs_dir)

    cases = make_cases()
    # write inputs and oracle
    oracle = {
        "schema": SCHEMA,
        "created_utc": utc_now(),
        "note": "Oracles derived independently in Python from case definitions; not copied from any backend output.",
        "big_constant": str(BIG),
        "cases": [],
        "mismatched_cases": [MISMATCHED_CASE],
    }
    for c in cases:
        inp = inputs_dir / f"{c['id']}.metta"
        inp.write_text(c["input_text"], encoding="utf-8")
        oracle["cases"].append({
            "id": c["id"], "kind": c["kind"], "path": c["path"], "op": c["op"], "n": c["n"],
            "input_sha256": sha256_file(inp),
            "expected_line_count": len(c["expected_answers"]),
            "expected_answers_sha256": sha256_bytes(expected_stdout("vm", c["expected_answers"]).encode("utf-8")), # vm form as canonical value list? no - store values
            "expected_values_sha256": sha256_bytes(("\n".join(c["expected_answers"]) + "\n").encode("utf-8")),
            "expected_first": c["expected_answers"][0],
            "expected_last": c["expected_answers"][-1],
            "notes": c["notes"],
        })
    write_json(out / "oracle.json", oracle)

    # provenance
    binaries = {}
    for role in ROLES:
        argv = role_argv(root, role)
        bin_path = Path(argv[0])
        binaries[role] = {
            "argv_prefix": argv,
            "path": str(bin_path),
            "exists": bin_path.exists(),
            "size": bin_path.stat().st_size if bin_path.exists() else None,
            "sha256": sha256_file(bin_path) if bin_path.exists() else None,
        }
    provenance = {
        "schema": SCHEMA,
        "created_utc": utc_now(),
        "image": args.image,
        "hostname": os.uname().nodename,
        "uname": " ".join(os.uname()),
        "python": sys.version,
        "cwd": os.getcwd(),
        "argv": sys.argv,
        "affinity_arg": args.affinity,
        "iterations": args.iterations,
        "warmups": args.warmups,
        "timeout_s": args.timeout,
        "pins": PINS,
        "expected_binary_sha256": EXPECTED_BINARY_SHA256,
        "expected_binary_size": EXPECTED_BINARY_SIZE,
        "binaries": binaries,
        "cpuinfo": cpu_info(),
        "cgroup": cgroup_info(),
        "loadavg_start": loadavg(),
        "meminfo_start": meminfo(),
        "env_selinux": os.environ.get("container"),
    }
    write_json(out / "provenance.json", provenance)

    # verify binaries
    for role, info in binaries.items():
        if not info["exists"]:
            print(f"FATAL: missing binary for {role}: {info['path']}", file=sys.stderr)
            sys.exit(2)
        if info["sha256"] != EXPECTED_BINARY_SHA256[role]:
            print(f"FATAL: sha256 mismatch for {role}: {info['sha256']} != {EXPECTED_BINARY_SHA256[role]}", file=sys.stderr)
            sys.exit(2)
        if info["size"] != EXPECTED_BINARY_SIZE[role]:
            print(f"FATAL: size mismatch for {role}: {info['size']} != {EXPECTED_BINARY_SIZE[role]}", file=sys.stderr)
            sys.exit(2)
    print(f"verified binaries: {len(binaries)} roles")

    env = os.environ.copy()
    samples_path = out / "samples.jsonl"
    blocks_path = out / "blocks.jsonl"
    # truncate if new
    for p in (samples_path, blocks_path):
        if p.exists():
            p.unlink()

    total = args.iterations * len(cases) * len(ROLES)
    done = 0
    failures = 0
    for it in range(args.iterations):
        warmup = it < args.warmups
        # balanced rotation
        rotated = ROLES[it % len(ROLES):] + ROLES[:it % len(ROLES)]
        for case in cases:
            block_rows = []
            for role in rotated:
                argv = role_argv(root, role)
                inp = inputs_dir / f"{case['id']}.metta"
                # capture load before
                load_before = loadavg()
                t_utc = utc_now()
                res = run_one(role, argv, inp, args.timeout, env)
                load_after = loadavg()
                ver = verify(res, role, case)
                # save raw original bytes (never re-encode decoded text)
                base = f"{case['id']}__{role}__iter{it}{'__warmup' if warmup else ''}"
                (raw / f"{base}.stdout").write_bytes(res["stdout_bytes"])
                (raw / f"{base}.stderr").write_bytes(res["stderr_bytes"])
                row = {
                    "schema": SCHEMA,
                    "ts_utc": t_utc,
                    "iteration": it,
                    "warmup": warmup,
                    "case_id": case["id"],
                    "kind": case["kind"],
                    "path_kind": case["path"],
                    "n": case["n"],
                    "role": role,
                    "argv": res["argv"],
                    "input_path": str(inp),
                    "input_sha256": sha256_file(inp),
                    "returncode": res["returncode"],
                    "timed_out": res["timed_out"],
                    "killed_with": res["killed_with"],
                    "incomplete_capture": res.get("incomplete_capture", False),
                    "wall_s": res["wall_s"],
                    "stdout_bytes": res["stdout_bytes_len"],
                    "stderr_bytes": res["stderr_bytes_len"],
                    "stdout_sha256": res["stdout_sha256"],
                    "stderr_sha256": res["stderr_sha256"],
                    "stdout_utf8_ok": res["stdout_utf8_ok"],
                    "stderr_utf8_ok": res["stderr_utf8_ok"],
                    "rusage": res["rusage"],
                    "loadavg_before": load_before,
                    "loadavg_after": load_after,
                    **ver,
                }
                append_jsonl(samples_path, row)
                block_rows.append(row)
                done += 1
                if not ver["oracle_match"]:
                    failures += 1
                    print(f"FAIL {base} rc={res['returncode']} match={ver['stdout_exact_match']} lines={ver['actual_line_count']}/{ver['expected_line_count']}", file=sys.stderr)
                elif done % 25 == 0 or done == total:
                    print(f"[{done}/{total}] ok {base} wall={res['wall_s']:.3f}s cpu={res['rusage'].get('cpu_s')}", flush=True)
            # block record
            block = {
                "schema": SCHEMA,
                "iteration": it,
                "warmup": warmup,
                "case_id": case["id"],
                "roles_order": rotated,
                "all_oracle_match": all(r["oracle_match"] for r in block_rows),
                "n_roles": len(block_rows),
            }
            append_jsonl(blocks_path, block)

    # summary
    samples = []
    with samples_path.open() as f:
        for line in f:
            if line.strip():
                samples.append(json.loads(line))
    summary = summarize(samples)
    summary["schema"] = SCHEMA
    summary["created_utc"] = utc_now()
    summary["total_samples"] = len(samples)
    summary["warmup_samples"] = sum(1 for s in samples if s["warmup"])
    summary["measured_samples"] = sum(1 for s in samples if not s["warmup"])
    summary["oracle_failures"] = sum(1 for s in samples if not s["oracle_match"])
    summary["measured_oracle_failures"] = sum(1 for s in samples if not s["warmup"] and not s["oracle_match"])
    summary["mismatched_cases"] = [MISMATCHED_CASE]
    summary["loadavg_end"] = loadavg()
    summary["meminfo_end"] = meminfo()
    write_json(out / "summary.json", summary)

    print(f"DONE samples={len(samples)} failures={summary['oracle_failures']} measured_failures={summary['measured_oracle_failures']}")
    if summary["measured_oracle_failures"]:
        sys.exit(1)


if __name__ == "__main__":
    main()
