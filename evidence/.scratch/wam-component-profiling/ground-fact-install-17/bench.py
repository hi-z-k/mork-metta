#!/usr/bin/env python3
"""Matched 3-way benchmark harness for Ticket 11 + Ticket 17 on pinned eec065f.

Roles:
- vm:           unchanged pinned eec065f VM binary
- stackfix_wam: pinned eec065f + Ticket 11 chunked Prolog bootstrap (no direct ground-fact opt)
- direct_wam:   pinned eec065f + Ticket 11 + Ticket 17 direct ground-fact batch install

Features:
- Fresh output directory (refuses to clobber existing output or differing inputs)
- Full provenance (binary/patch/source/input SHA-256, host/CPU/governor/cgroup/affinity/herdr-heavy)
- Raw stdout and stderr preserved per invocation with SHA-256 hashes
- Enforced per-invocation timeout (default 120s) with process-group kill
- Enforced load gate (default load1 < 2.0) checked at start and before every block
- Exact balanced role rotations across all 6 permutations (12 measured blocks + 1 warmup)
- Strict independent oracles + pairwise semantic equivalence verification
- Skips cross-role speed claims when semantics are not equivalent
"""
from __future__ import annotations

import argparse
import fcntl
import hashlib
import itertools
import json
import os
import platform
import random
import re
import selectors
import shutil
import signal
import statistics
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

ROOT = Path("/home/hi-z-k/Projects/mork-metta")
BASE_DIR = ROOT / ".scratch/wam-component-profiling/ground-fact-install-17"
LONG_PROBES_DIR = ROOT / ".scratch/wam-component-profiling/phase-instrumentation/long-probes"

PINNED_GIT_REV = "eec065fe5f473517fd6dd8c9466b2ebdcd11fac1"

DEFAULT_VM_BIN = (
    ROOT
    / ".scratch/wam-component-profiling/phase-instrumentation/target-plain-host/release/mork-metta"
)
DEFAULT_STACKFIX_BIN = BASE_DIR / "bin/mork-metta-stackfix"
DEFAULT_DIRECT_BIN = BASE_DIR / "bin/mork-metta-direct"

ROLE_NAMES = ["vm", "stackfix_wam", "direct_wam"]
ROLE_PERMUTATIONS: list[tuple[str, ...]] = list(itertools.permutations(ROLE_NAMES))
ROLE_PAIRS: list[tuple[str, str]] = [
    ("stackfix_wam", "direct_wam"),
    ("vm", "direct_wam"),
    ("vm", "stackfix_wam"),
]
ALL_CASE_NAMES = [
    "facts_only_20000",
    "join_none_20000",
    "broad_match_20000",
    "inc_rule_20000",
    "mixed_control_5000",
]

INT_TOKEN_RE = re.compile(r"^[0-9]+$")


def utc_now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def utc_stamp() -> str:
    return datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def sha256_json(obj: Any) -> str:
    encoded = json.dumps(obj, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return sha256_bytes(encoded)


def read_text_opt(path: str | Path) -> str | None:
    try:
        return Path(path).read_text(encoding="utf-8").strip()
    except OSError:
        return None


def read_loadavg() -> dict[str, float] | None:
    try:
        l1, l5, l15 = os.getloadavg()
        return {"load1": l1, "load5": l5, "load15": l15}
    except OSError:
        parts = read_text_opt("/proc/loadavg")
        if not parts:
            return None
        toks = parts.split()
        return {"load1": float(toks[0]), "load5": float(toks[1]), "load15": float(toks[2])}


def read_load1() -> float:
    la = read_loadavg()
    if la is None:
        raise RuntimeError("unable to read system loadavg")
    return la["load1"]


def read_meminfo() -> dict[str, str] | None:
    out: dict[str, str] = {}
    try:
        for line in Path("/proc/meminfo").read_text(encoding="utf-8").splitlines():
            if ":" not in line:
                continue
            k, v = line.split(":", 1)
            if k in ("MemTotal", "MemAvailable", "SwapFree"):
                out[k] = v.strip()
    except OSError:
        return None
    return out or None


def read_cpu_info(taskset_cpu: str) -> dict[str, Any]:
    model = None
    logical = 0
    try:
        for line in Path("/proc/cpuinfo").read_text(encoding="utf-8").splitlines():
            if line.startswith("model name") and model is None:
                model = line.split(":", 1)[1].strip()
            if line.startswith("processor"):
                logical += 1
    except OSError:
        pass
    cpu_ids = [c.strip() for c in taskset_cpu.split(",") if c.strip()]
    governors = {
        f"cpu{cid}": read_text_opt(f"/sys/devices/system/cpu/cpu{cid}/cpufreq/scaling_governor")
        for cid in cpu_ids
    }
    if "cpu0" not in governors:
        governors["cpu0"] = read_text_opt("/sys/devices/system/cpu/cpu0/cpufreq/scaling_governor")
    try:
        aff = sorted(os.sched_getaffinity(0))
    except OSError:
        aff = None
    return {
        "model": model,
        "logical_cpus": logical or None,
        "governors": governors,
        "runner_sched_affinity": aff,
    }


def read_cgroup_info() -> dict[str, str | None]:
    return {
        "cpu_max": read_text_opt("/sys/fs/cgroup/cpu.max"),
        "memory_max": read_text_opt("/sys/fs/cgroup/memory.max"),
        "cpuset_effective": read_text_opt("/sys/fs/cgroup/cpuset.cpus.effective"),
        "cgroup_self": read_text_opt("/proc/self/cgroup"),
    }


def detect_herdr_heavy() -> dict[str, Any]:
    """Inspect process ancestry and lock file state for herdr-heavy serialization."""
    xdg_runtime = os.environ.get("XDG_RUNTIME_DIR", "/tmp")
    lock_path = os.environ.get("HERDR_HEAVY_LOCK") or os.path.join(xdg_runtime, "herdr-heavy.lock")
    ancestors: list[dict[str, Any]] = []
    herdr_ancestor_pids: list[int] = []
    pid = os.getppid()
    seen: set[int] = set()
    while pid > 1 and pid not in seen:
        seen.add(pid)
        cmd_bytes = b""
        try:
            cmd_bytes = Path(f"/proc/{pid}/cmdline").read_bytes()
        except OSError:
            pass
        argv = [p.decode("utf-8", errors="replace") for p in cmd_bytes.split(b"\0") if p]
        ancestors.append({"pid": pid, "argv": argv})
        if any("herdr-heavy" in Path(arg).name or "herdr-heavy" in arg for arg in argv):
            herdr_ancestor_pids.append(pid)
        stat_txt = read_text_opt(f"/proc/{pid}/stat")
        if not stat_txt:
            break
        rparen = stat_txt.rfind(")")
        if rparen == -1:
            break
        rest = stat_txt[rparen + 2 :].split()
        if len(rest) < 2:
            break
        pid = int(rest[1])

    lock_held_externally = False
    if os.path.exists(lock_path):
        fd = None
        try:
            fd = os.open(lock_path, os.O_RDONLY)
            try:
                fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
                fcntl.flock(fd, fcntl.LOCK_UN)
            except BlockingIOError:
                lock_held_externally = True
        except OSError:
            pass
        finally:
            if fd is not None:
                os.close(fd)

    active = bool(herdr_ancestor_pids and lock_held_externally)
    return {
        "active": active,
        "herdr_ancestor_pids": herdr_ancestor_pids,
        "lock_path": lock_path,
        "lock_held": lock_held_externally,
    }


def check_load_gate(max_load1: float, wait_s: float = 0.0, poll_s: float = 2.0) -> dict[str, Any]:
    """Enforce load1 < max_load1, optionally polling up to wait_s seconds."""
    t0 = time.monotonic()
    l1 = read_load1()
    waited = 0.0
    while l1 >= max_load1 and (time.monotonic() - t0) < wait_s:
        remaining = wait_s - (time.monotonic() - t0)
        time.sleep(min(poll_s, max(0.05, remaining)))
        l1 = read_load1()
    waited = time.monotonic() - t0
    passed = l1 < max_load1
    return {
        "passed": passed,
        "load1": l1,
        "max_load1": max_load1,
        "waited_s": round(waited, 3),
    }


def expected_facts_only_bytes() -> bytes:
    return "".join(f"(jn {i})\n" for i in range(1, 20_001)).encode("utf-8")


def expected_mixed_control_bytes() -> bytes:
    lines = [
        "(: lookup (-> Atom Atom))",
        "(= (lookup $k) (match &self (kv $k $v) $v))",
        "(= (dyn 1) 10)",
    ]
    for i in range(1, 4501):
        lines.append(f"(kv {i} {i * 2})")
    for i in range(4501, 4701):
        lines.append(f"(kv {i} {i}.5)")
    for i in range(4701, 4851):
        lines.append(f"(kv {i} (cons c{i} ()))")
    for i in range(4851, 5001):
        lines.append(f"(tag $x {i})")
    lines.extend(
        [
            "(kv 9999 18446744073709551616)",
            "!(lookup 1)",
            "!(lookup 4501)",
            "!(lookup 4701)",
            "!(lookup 9999)",
            "!(let $_ (add-atom &self (= (dyn 2) 20)) (dyn 2))",
        ]
    )
    return ("\n".join(lines) + "\n").encode("utf-8")


def ensure_deterministic_input(path: Path, expected_bytes: bytes) -> None:
    """Write deterministic input if missing; refuse to overwrite differing contents."""
    if path.exists():
        actual = path.read_bytes()
        if actual != expected_bytes:
            raise RuntimeError(
                f"refusing to clobber differing existing input file {path} "
                f"(actual sha256={sha256_bytes(actual)}, expected sha256={sha256_bytes(expected_bytes)})"
            )
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(expected_bytes)


def build_cases(
    inputs_dir: Path,
    long_probes_dir: Path = LONG_PROBES_DIR,
    selected_cases: list[str] | None = None,
) -> dict[str, dict[str, Any]]:
    oracle_path = long_probes_dir / "oracle.json"
    oracle_raw = oracle_path.read_bytes()
    long_oracle = {c["id"]: c for c in json.loads(oracle_raw.decode("utf-8"))["cases"]}

    # Independent cross-check against oracle.json
    expected_broad_sorted = [str(10 * k) for k in range(1, 2001)]
    expected_inc_ordered = [str(i + 1) for i in range(1, 20_001)]
    if long_oracle["broad_match_20000"]["expected_multiset_sorted"] != expected_broad_sorted:
        raise RuntimeError("oracle.json broad_match_20000 does not match independent formula")
    if long_oracle["inc_rule_20000"]["expected_answers_ordered"] != expected_inc_ordered:
        raise RuntimeError("oracle.json inc_rule_20000 does not match independent formula")
    if long_oracle["join_none_20000"]["expected_count"] != 0:
        raise RuntimeError("oracle.json join_none_20000 expected_count != 0")

    facts_only_path = inputs_dir / "facts_only_20000.metta"
    ensure_deterministic_input(facts_only_path, expected_facts_only_bytes())

    mixed_path = inputs_dir / "mixed_control_5000.metta"
    ensure_deterministic_input(mixed_path, expected_mixed_control_bytes())

    all_cases: dict[str, dict[str, Any]] = {
        "facts_only_20000": {
            "name": "facts_only_20000",
            "path": str(facts_only_path),
            "kind": "empty",
            "category": "facts_only_20k",
            "oracle_source": "independent_formula:empty_stdout",
        },
        "join_none_20000": {
            "name": "join_none_20000",
            "path": str(long_probes_dir / "inputs/join_none_20000.metta"),
            "kind": "join_none",
            "category": "join_20k",
            "oracle_source": f"independent_formula+oracle_json:{sha256_bytes(oracle_raw)}",
        },
        "broad_match_20000": {
            "name": "broad_match_20000",
            "path": str(long_probes_dir / "inputs/broad_match_20000.metta"),
            "kind": "broad_match",
            "category": "broad_20k",
            "expected_sorted": expected_broad_sorted,
            "oracle_source": f"independent_formula+oracle_json:{sha256_bytes(oracle_raw)}",
        },
        "inc_rule_20000": {
            "name": "inc_rule_20000",
            "path": str(long_probes_dir / "inputs/inc_rule_20000.metta"),
            "kind": "inc_rule",
            "category": "control_rule_20k",
            "expected_ordered": expected_inc_ordered,
            "oracle_source": f"independent_formula+oracle_json:{sha256_bytes(oracle_raw)}",
        },
        "mixed_control_5000": {
            "name": "mixed_control_5000",
            "path": str(mixed_path),
            "kind": "mixed_control",
            "category": "control_mixed_5k",
            "expected_wam_tokens": ["2", "4501.5", "(c4701)", "18446744073709551616", "20"],
            "expected_vm_tokens": [
                "2",
                "4501.5",
                "(cons c4701 ())",
                "18446744073709551616",
                "20",
            ],
            "oracle_source": "independent_formula:mixed_control_5000",
        },
    }

    if selected_cases is not None:
        missing = [c for c in selected_cases if c not in all_cases]
        if missing:
            raise ValueError(f"unknown case(s): {missing}")
        all_cases = {k: all_cases[k] for k in selected_cases}

    for cname, c in all_cases.items():
        p = Path(c["path"])
        if not p.is_file():
            raise FileNotFoundError(f"input file missing for {cname}: {p}")
        c["input_sha256"] = sha256_file(p)
        c["input_size_bytes"] = p.stat().st_size

    return all_cases


def evaluate_oracle(
    case: dict[str, Any],
    role: str,
    stdout_bytes: bytes,
    stderr_bytes: bytes,
    exit_code: int,
    timed_out: bool,
) -> dict[str, Any]:
    """Strict independent oracle check plus canonical semantic representation."""
    stderr_empty = len(stderr_bytes) == 0
    if timed_out:
        return {
            "oracle_ok": False,
            "oracle_reason": "timeout",
            "stderr_empty": stderr_empty,
            "semantic_ok": False,
            "semantic_repr": None,
            "semantic_sha256": None,
            "info": {},
        }
    if exit_code != 0:
        return {
            "oracle_ok": False,
            "oracle_reason": f"exit={exit_code}",
            "stderr_empty": stderr_empty,
            "semantic_ok": False,
            "semantic_repr": None,
            "semantic_sha256": None,
            "info": {},
        }
    if not stderr_empty:
        return {
            "oracle_ok": False,
            "oracle_reason": f"unexpected_stderr_bytes={len(stderr_bytes)}",
            "stderr_empty": False,
            "semantic_ok": False,
            "semantic_repr": None,
            "semantic_sha256": None,
            "info": {},
        }

    try:
        stdout_text = stdout_bytes.decode("utf-8", errors="strict")
    except UnicodeDecodeError as exc:
        return {
            "oracle_ok": False,
            "oracle_reason": f"stdout_invalid_utf8:{exc}",
            "stderr_empty": True,
            "semantic_ok": False,
            "semantic_repr": None,
            "semantic_sha256": None,
            "info": {},
        }

    kind = case["kind"]
    is_wam = role != "vm"

    def fail(reason: str) -> dict[str, Any]:
        return {
            "oracle_ok": False,
            "oracle_reason": reason,
            "stderr_empty": True,
            "semantic_ok": False,
            "semantic_repr": None,
            "semantic_sha256": None,
            "info": {},
        }

    if kind == "empty":
        if stdout_bytes != b"":
            return fail(f"expected_empty_stdout_got_bytes={len(stdout_bytes)}")
        sem = {"kind": "empty"}
        return {
            "oracle_ok": True,
            "oracle_reason": "",
            "stderr_empty": True,
            "semantic_ok": True,
            "semantic_repr": sem,
            "semantic_sha256": sha256_json(sem),
            "info": {},
        }

    if not stdout_text.endswith("\n"):
        return fail("missing_trailing_newline")
    lines = stdout_text[:-1].split("\n")

    if kind == "join_none":
        if len(lines) != 1:
            return fail(f"line_count={len(lines)}")
        want = "[()]" if is_wam else "()"
        if lines[0] != want:
            return fail(f"got={lines[0][:40]!r} want={want!r}")
        sem = {"kind": "collapse_multiset", "tokens": []}
        return {
            "oracle_ok": True,
            "oracle_reason": "",
            "stderr_empty": True,
            "semantic_ok": True,
            "semantic_repr": sem,
            "semantic_sha256": sha256_json(sem),
            "info": {},
        }

    if kind == "broad_match":
        if len(lines) != 1:
            return fail(f"line_count={len(lines)}")
        line = lines[0]
        if is_wam:
            if not (line.startswith("[(") and line.endswith(")]")):
                return fail(f"bad_wam_collapse_format:{line[:40]!r}")
            inner = line[2:-2]
        else:
            if not (line.startswith("(") and line.endswith(")")):
                return fail(f"bad_vm_collapse_format:{line[:40]!r}")
            inner = line[1:-1]
        if not inner:
            return fail("empty_collapse_inner")
        toks = inner.split(" ")
        if any(not INT_TOKEN_RE.match(t) for t in toks):
            return fail("non_integer_or_whitespace_token")
        if len(toks) != 2000 or len(set(toks)) != 2000:
            return fail(f"count={len(toks)} unique={len(set(toks))}")
        sorted_toks = sorted(toks, key=int)
        if sorted_toks != case["expected_sorted"]:
            return fail("multiset_mismatch")
        sem = {"kind": "collapse_multiset", "tokens": sorted_toks}
        return {
            "oracle_ok": True,
            "oracle_reason": "",
            "stderr_empty": True,
            "semantic_ok": True,
            "semantic_repr": sem,
            "semantic_sha256": sha256_json(sem),
            "info": {
                "order_matches_canonical": toks == case["expected_sorted"],
                "actual_order_sha256": sha256_bytes(inner.encode("utf-8")),
            },
        }

    if kind == "inc_rule":
        expected = case["expected_ordered"]
        if len(lines) != len(expected):
            return fail(f"line_count={len(lines)} want={len(expected)}")
        toks: list[str] = []
        for idx, line in enumerate(lines):
            if is_wam:
                if not (len(line) >= 3 and line.startswith("[") and line.endswith("]")):
                    return fail(f"bad_wam_line_format_at_{idx}:{line[:40]!r}")
                tok = line[1:-1]
            else:
                tok = line
            if not INT_TOKEN_RE.match(tok):
                return fail(f"non_integer_token_at_{idx}:{tok[:40]!r}")
            toks.append(tok)
        if len(set(toks)) != len(expected):
            return fail(f"duplicate_answers unique={len(set(toks))} want={len(expected)}")
        if toks != expected:
            return fail("ordered_mismatch")
        sem = {"kind": "ordered_lines", "answers": toks}
        return {
            "oracle_ok": True,
            "oracle_reason": "",
            "stderr_empty": True,
            "semantic_ok": True,
            "semantic_repr": sem,
            "semantic_sha256": sha256_json(sem),
            "info": {},
        }

    if kind == "mixed_control":
        want = case["expected_wam_tokens"] if is_wam else case["expected_vm_tokens"]
        if len(lines) != len(want):
            return fail(f"line_count={len(lines)} want={len(want)}")
        toks = []
        for idx, line in enumerate(lines):
            if is_wam:
                if not (len(line) >= 2 and line.startswith("[") and line.endswith("]")):
                    return fail(f"bad_wam_line_format_at_{idx}:{line[:40]!r}")
                tok = line[1:-1]
            else:
                tok = line
            toks.append(tok)
        if toks != want:
            return fail(f"got={toks!r} want={want!r}")
        sem = {"kind": "ordered_lines", "answers": toks}
        return {
            "oracle_ok": True,
            "oracle_reason": "",
            "stderr_empty": True,
            "semantic_ok": True,
            "semantic_repr": sem,
            "semantic_sha256": sha256_json(sem),
            "info": {},
        }

    raise ValueError(f"unknown case kind: {kind}")


def run_one(argv: list[str], timeout_s: float, cwd: Path) -> dict[str, Any]:
    """Execute one subprocess with strict wall timeout, process-group kill, and rusage."""
    t0 = time.perf_counter_ns()
    proc = subprocess.Popen(
        argv,
        cwd=str(cwd),
        stdin=subprocess.DEVNULL,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        start_new_session=True,
    )
    assert proc.stdout is not None and proc.stderr is not None
    sel = selectors.DefaultSelector()
    sel.register(proc.stdout, selectors.EVENT_READ, "out")
    sel.register(proc.stderr, selectors.EVENT_READ, "err")

    stdout_chunks: list[bytes] = []
    stderr_chunks: list[bytes] = []
    timed_out = False
    deadline = time.monotonic() + timeout_s
    wait_status: int | None = None
    rusage: os.struct_rusage | None = None

    def try_reap() -> bool:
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

    def drain_ready(timeout: float) -> bool:
        did_read = False
        for key, _ in sel.select(timeout=timeout):
            data = os.read(key.fileobj.fileno(), 65536)
            if not data:
                try:
                    sel.unregister(key.fileobj)
                except Exception:
                    pass
                continue
            did_read = True
            if key.data == "out":
                stdout_chunks.append(data)
            else:
                stderr_chunks.append(data)
        return did_read

    try:
        while True:
            drain_ready(0.05)
            if try_reap():
                while sel.get_map() and drain_ready(0.0):
                    pass
                break
            if time.monotonic() > deadline:
                timed_out = True
                try:
                    os.killpg(proc.pid, signal.SIGKILL)
                except ProcessLookupError:
                    pass
                except Exception:
                    try:
                        proc.kill()
                    except Exception:
                        pass
                try:
                    _, ws, ru = os.wait4(proc.pid, 0)
                    wait_status, rusage = ws, ru
                except ChildProcessError:
                    wait_status = None
                while sel.get_map() and drain_ready(0.02):
                    pass
                break
    finally:
        t1 = time.perf_counter_ns()
        try:
            sel.close()
        except Exception:
            pass
        for stream in (proc.stdout, proc.stderr):
            try:
                stream.close()
            except Exception:
                pass

    term_signal: int | None = None
    if wait_status is None:
        exit_code = -1
    elif os.WIFEXITED(wait_status):
        exit_code = os.WEXITSTATUS(wait_status)
    elif os.WIFSIGNALED(wait_status):
        term_signal = os.WTERMSIG(wait_status)
        exit_code = 128 + term_signal
    else:
        exit_code = -1

    wall_ns = t1 - t0
    return {
        "exit_code": exit_code,
        "term_signal": term_signal,
        "timed_out": timed_out,
        "wall_ns": wall_ns,
        "wall_s": wall_ns / 1e9,
        "user_s": float(rusage.ru_utime) if rusage else None,
        "sys_s": float(rusage.ru_stime) if rusage else None,
        "max_rss_kb": int(rusage.ru_maxrss) if rusage else None,
        "stdout_bytes": b"".join(stdout_chunks),
        "stderr_bytes": b"".join(stderr_chunks),
    }


def bootstrap_ratio_ci(
    xs: list[float], ys: list[float], seed: int = 17, resamples: int = 2000
) -> tuple[float, float, float]:
    """Paired block bootstrap 95% CI on median(xs) / median(ys)."""
    if len(xs) != len(ys) or not xs:
        raise ValueError("paired inputs must be non-empty and equal length")
    rng = random.Random(seed)
    n = len(xs)
    est = statistics.median(xs) / statistics.median(ys)
    boots = []
    for _ in range(resamples):
        idxs = [rng.randrange(n) for _ in range(n)]
        bx = [xs[i] for i in idxs]
        by = [ys[i] for i in idxs]
        boots.append(statistics.median(bx) / statistics.median(by))
    boots.sort()
    return est, boots[int(0.025 * len(boots))], boots[int(0.975 * len(boots))]


def iqr(vals: list[float]) -> float:
    if len(vals) < 2:
        return 0.0
    qs = statistics.quantiles(vals, n=4, method="inclusive")
    return qs[2] - qs[0]


def write_json(path: Path, obj: Any) -> None:
    path.write_text(json.dumps(obj, indent=2) + "\n", encoding="utf-8")


def append_jsonl(path: Path, obj: Any) -> None:
    with path.open("a", encoding="utf-8") as f:
        f.write(json.dumps(obj) + "\n")


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    ap = argparse.ArgumentParser(description="Matched 3-role benchmark harness (Ticket 11 + 17)")
    ap.add_argument(
        "--out",
        default=None,
        help="Fresh output directory (must NOT already exist). Default: results/bench-<UTCSTAMP>",
    )
    ap.add_argument("--inputs-dir", default=str(BASE_DIR / "inputs"))
    ap.add_argument("--long-probes-dir", default=str(LONG_PROBES_DIR))
    ap.add_argument("--vm-bin", default=str(DEFAULT_VM_BIN))
    ap.add_argument("--stackfix-bin", default=str(DEFAULT_STACKFIX_BIN))
    ap.add_argument("--direct-bin", default=str(DEFAULT_DIRECT_BIN))
    ap.add_argument("--warmups", type=int, default=1)
    ap.add_argument("--measured-blocks", type=int, default=12)
    ap.add_argument("--allow-unbalanced", action="store_true")
    ap.add_argument("--timeout-s", type=float, default=120.0)
    ap.add_argument("--max-load1", type=float, default=2.0)
    ap.add_argument("--load-wait-s", type=float, default=0.0)
    ap.add_argument("--taskset-cpu", default="0")
    ap.add_argument("--allow-no-herdr-heavy", action="store_true")
    ap.add_argument("--cases", default=None, help="Optional comma-separated subset of cases")
    ap.add_argument("--cwd", default=str(ROOT))
    return ap.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    run_id = utc_stamp()
    started_utc = utc_now()

    if args.warmups < 0:
        print("error: --warmups must be >= 0", file=sys.stderr)
        return 2
    if args.measured_blocks <= 0:
        print("error: --measured-blocks must be > 0", file=sys.stderr)
        return 2
    if args.measured_blocks % 6 != 0 and not args.allow_unbalanced:
        print(
            f"error: --measured-blocks ({args.measured_blocks}) must be a multiple of 6 "
            "to balance all 3! = 6 role permutations (pass --allow-unbalanced to override)",
            file=sys.stderr,
        )
        return 2
    if args.timeout_s <= 0:
        print("error: --timeout-s must be > 0", file=sys.stderr)
        return 2

    if shutil.which("taskset") is None:
        print("error: taskset executable not found in PATH", file=sys.stderr)
        return 2

    herdr_info = detect_herdr_heavy()
    if not herdr_info["active"] and not args.allow_no_herdr_heavy:
        print(
            "error: benchmark must run under herdr-heavy (or pass --allow-no-herdr-heavy); "
            f"detected={herdr_info}",
            file=sys.stderr,
        )
        return 2

    out_dir = Path(args.out) if args.out else (BASE_DIR / "results" / f"bench-{run_id}")
    if out_dir.exists():
        print(f"error: refusing to clobber existing output path: {out_dir}", file=sys.stderr)
        return 2

    role_bins = {
        "vm": Path(args.vm_bin),
        "stackfix_wam": Path(args.stackfix_bin),
        "direct_wam": Path(args.direct_bin),
    }
    role_prefixes = {
        "vm": [],
        "stackfix_wam": ["--wam"],
        "direct_wam": ["--wam"],
    }
    for rname, bpath in role_bins.items():
        if not bpath.is_file() or not os.access(bpath, os.X_OK):
            print(f"error: binary for role {rname} missing or not executable: {bpath}", file=sys.stderr)
            return 2

    selected_cases = [c.strip() for c in args.cases.split(",") if c.strip()] if args.cases else None
    cases = build_cases(
        Path(args.inputs_dir),
        long_probes_dir=Path(args.long_probes_dir),
        selected_cases=selected_cases,
    )

    # Create output directory strictly fresh (no clobber)
    try:
        out_dir.mkdir(parents=True, exist_ok=False)
    except FileExistsError:
        print(f"error: refusing to clobber existing output path: {out_dir}", file=sys.stderr)
        return 2
    raw_stdout_dir = out_dir / "raw" / "stdout"
    raw_stderr_dir = out_dir / "raw" / "stderr"
    raw_stdout_dir.mkdir(parents=True, exist_ok=False)
    raw_stderr_dir.mkdir(parents=True, exist_ok=False)

    bin_provenance_start = {
        rname: {
            "path": str(bpath),
            "sha256": sha256_file(bpath),
            "size_bytes": bpath.stat().st_size,
            "mtime_utc": datetime.fromtimestamp(bpath.stat().st_mtime, tz=timezone.utc).strftime(
                "%Y-%m-%dT%H:%M:%SZ"
            ),
            "args_prefix": role_prefixes[rname],
        }
        for rname, bpath in role_bins.items()
    }

    patch_paths = {
        "stackfix": BASE_DIR / "patches/0001-stack-fix-eec065f.patch",
        "direct": BASE_DIR / "patches/0002-direct-ground-fact-eec065f.patch",
    }
    patch_provenance = {
        k: {
            "path": str(p),
            "exists": p.exists(),
            "sha256": sha256_file(p) if p.exists() else None,
        }
        for k, p in patch_paths.items()
    }

    load_start = read_loadavg()
    mem_start = read_meminfo()
    cpu_info = read_cpu_info(args.taskset_cpu)
    cgroup_info = read_cgroup_info()

    samples_jsonl_path = out_dir / "samples.jsonl"
    records: list[dict[str, Any]] = []
    summary: dict[str, dict[str, Any]] = {}

    abort_reason: str | None = None
    abort_exit_code = 0

    def finalize_provenance_and_exit(exit_code: int) -> int:
        bin_sha_end = {rname: sha256_file(bpath) for rname, bpath in role_bins.items()}
        bin_hash_stable = all(
            bin_sha_end[r] == bin_provenance_start[r]["sha256"] for r in ROLE_NAMES
        )
        provenance = {
            "schema": "wam.ground_fact_benchmark.provenance.v2",
            "run_id": run_id,
            "started_utc": started_utc,
            "ended_utc": utc_now(),
            "pinned_git_rev": PINNED_GIT_REV,
            "host": {
                "node": platform.node(),
                "kernel": platform.release(),
                "machine": platform.machine(),
            },
            "cpu": cpu_info,
            "cgroup": cgroup_info,
            "loadavg_start": load_start,
            "loadavg_end": read_loadavg(),
            "meminfo_start": mem_start,
            "meminfo_end": read_meminfo(),
            "execution": {
                "cwd": args.cwd,
                "taskset_cpu": args.taskset_cpu,
                "timeout_s": args.timeout_s,
                "max_load1": args.max_load1,
                "load_wait_s": args.load_wait_s,
                "warmups": args.warmups,
                "measured_blocks": args.measured_blocks,
                "rotation_scheme": "balanced_all_6_permutations",
                "herdr_heavy": herdr_info,
            },
            "binaries": bin_provenance_start,
            "binaries_sha256_end": bin_sha_end,
            "binaries_unchanged_during_run": bin_hash_stable,
            "patches": patch_provenance,
            "inputs": {
                cname: {
                    "path": c["path"],
                    "sha256": c["input_sha256"],
                    "size_bytes": c["input_size_bytes"],
                    "oracle_source": c["oracle_source"],
                }
                for cname, c in cases.items()
            },
            "status": {
                "completed": abort_reason is None,
                "abort_reason": abort_reason,
                "exit_code": exit_code,
                "sample_count": len(records),
            },
        }
        write_json(out_dir / "provenance.json", provenance)
        if summary:
            write_json(out_dir / "summary.json", summary)
        return exit_code

    # Initial load gate before starting
    initial_gate = check_load_gate(args.max_load1, wait_s=args.load_wait_s)
    if not initial_gate["passed"]:
        abort_reason = (
            f"load_gate_failed_at_start: load1={initial_gate['load1']:.2f} "
            f">= max_load1={args.max_load1:.2f} (waited {initial_gate['waited_s']}s)"
        )
        print(f"LOAD GATE ABORT: {abort_reason}", file=sys.stderr)
        return finalize_provenance_and_exit(3)

    cwd_path = Path(args.cwd)
    case_items = list(cases.items())
    for case_idx, (cname, case) in enumerate(case_items):
        by_role_meas: dict[str, list[dict[str, Any]]] = {r: [] for r in ROLE_NAMES}
        case_records: list[dict[str, Any]] = []
        position_counts: dict[str, dict[str, int]] = {
            r: {"pos0": 0, "pos1": 0, "pos2": 0} for r in ROLE_NAMES
        }

        total_blocks = args.warmups + args.measured_blocks
        for blk in range(total_blocks):
            warmup = blk < args.warmups
            gate = check_load_gate(args.max_load1, wait_s=args.load_wait_s)
            if not gate["passed"]:
                abort_reason = (
                    f"load_gate_failed_before_block: case={cname} blk={blk} "
                    f"load1={gate['load1']:.2f} >= max_load1={args.max_load1:.2f}"
                )
                print(f"LOAD GATE ABORT: {abort_reason}", file=sys.stderr)
                return finalize_provenance_and_exit(3)

            if warmup:
                order = list(ROLE_PERMUTATIONS[0])
            else:
                meas_idx = blk - args.warmups
                perm_idx = (meas_idx + case_idx) % len(ROLE_PERMUTATIONS)
                order = list(ROLE_PERMUTATIONS[perm_idx])
                for pos, r in enumerate(order):
                    position_counts[r][f"pos{pos}"] += 1

            load_before = gate["load1"]
            block_tag = "warmup" if warmup else "meas"

            for pos, role in enumerate(order):
                cmd = ["taskset", "-c", args.taskset_cpu, str(role_bins[role]), *role_prefixes[role], case["path"]]
                res = run_one(cmd, timeout_s=args.timeout_s, cwd=cwd_path)

                raw_stem = f"{cname}_blk{blk:02d}_{block_tag}_{role}"
                out_file = raw_stdout_dir / f"{raw_stem}.out"
                err_file = raw_stderr_dir / f"{raw_stem}.err"
                out_file.write_bytes(res["stdout_bytes"])
                err_file.write_bytes(res["stderr_bytes"])

                oracle = evaluate_oracle(
                    case=case,
                    role=role,
                    stdout_bytes=res["stdout_bytes"],
                    stderr_bytes=res["stderr_bytes"],
                    exit_code=res["exit_code"],
                    timed_out=res["timed_out"],
                )
                load_after_sample = read_load1()
                rec = {
                    "schema": "wam.ground_fact_benchmark.sample.v2",
                    "run_id": run_id,
                    "case": cname,
                    "block": blk,
                    "warmup": warmup,
                    "role": role,
                    "position_in_block": pos,
                    "order": order,
                    "argv": cmd,
                    "bin_sha256": bin_provenance_start[role]["sha256"],
                    "input_path": case["path"],
                    "input_sha256": case["input_sha256"],
                    "load1_before_block": load_before,
                    "load1_after_sample": load_after_sample,
                    "load_flagged_post": load_after_sample >= args.max_load1,
                    "governor": cpu_info["governors"].get("cpu0"),
                    "exit_code": res["exit_code"],
                    "term_signal": res["term_signal"],
                    "timed_out": res["timed_out"],
                    "oracle_ok": oracle["oracle_ok"],
                    "oracle_reason": oracle["oracle_reason"],
                    "stderr_empty": oracle["stderr_empty"],
                    "semantic_ok": oracle["semantic_ok"],
                    "semantic_sha256": oracle["semantic_sha256"],
                    "oracle_info": oracle["info"],
                    "wall_ns": res["wall_ns"],
                    "wall_s": res["wall_s"],
                    "user_s": res["user_s"],
                    "sys_s": res["sys_s"],
                    "max_rss_kb": res["max_rss_kb"],
                    "stdout_bytes": len(res["stdout_bytes"]),
                    "stderr_bytes": len(res["stderr_bytes"]),
                    "stdout_sha256": sha256_bytes(res["stdout_bytes"]),
                    "stderr_sha256": sha256_bytes(res["stderr_bytes"]),
                    "stdout_relpath": str(out_file.relative_to(out_dir)),
                    "stderr_relpath": str(err_file.relative_to(out_dir)),
                }
                append_jsonl(samples_jsonl_path, rec)
                records.append(rec)
                case_records.append(rec)

                if not warmup:
                    by_role_meas[role].append(rec)

                if not oracle["oracle_ok"]:
                    abort_reason = (
                        f"oracle_fail: case={cname} role={role} blk={blk} "
                        f"reason={oracle['oracle_reason']}"
                    )
                    print(f"ORACLE FAIL: {abort_reason}", file=sys.stderr)
                    return finalize_provenance_and_exit(2)

        # Pairwise semantic equivalence across all blocks (warmup + measured)
        by_blk_role: dict[tuple[int, str], dict[str, Any]] = {
            (r["block"], r["role"]): r for r in case_records
        }
        semantic_equiv: dict[str, dict[str, Any]] = {}
        for ra, rb in ROLE_PAIRS:
            key = f"{ra}_vs_{rb}"
            mismatches = []
            for blk in range(total_blocks):
                rec_a = by_blk_role[(blk, ra)]
                rec_b = by_blk_role[(blk, rb)]
                if not (rec_a["semantic_ok"] and rec_b["semantic_ok"]):
                    mismatches.append({"block": blk, "reason": "semantic_parse_failed"})
                    break
                if rec_a["semantic_sha256"] != rec_b["semantic_sha256"]:
                    mismatches.append(
                        {
                            "block": blk,
                            "reason": "semantic_sha256_mismatch",
                            f"{ra}_semantic_sha256": rec_a["semantic_sha256"],
                            f"{rb}_semantic_sha256": rec_b["semantic_sha256"],
                        }
                    )
                    break
            semantic_equiv[key] = {
                "roles": [ra, rb],
                "equivalent": len(mismatches) == 0,
                "mismatches": mismatches,
            }

        role_stats: dict[str, dict[str, Any]] = {}
        for role in ROLE_NAMES:
            rs = by_role_meas[role]
            walls = [r["wall_s"] for r in rs]
            users = [r["user_s"] for r in rs if r["user_s"] is not None]
            syss = [r["sys_s"] for r in rs if r["sys_s"] is not None]
            rsss = [float(r["max_rss_kb"]) for r in rs if r["max_rss_kb"] is not None]
            role_stats[role] = {
                "n_measured": len(rs),
                "oracle_pass": all(r["oracle_ok"] for r in rs),
                "median_wall_s": statistics.median(walls),
                "min_wall_s": min(walls),
                "max_wall_s": max(walls),
                "iqr_wall_s": iqr(walls),
                "median_user_s": statistics.median(users) if users else None,
                "median_sys_s": statistics.median(syss) if syss else None,
                "median_rss_kb": statistics.median(rsss) if rsss else None,
                "position_counts": position_counts[role],
            }

        comparisons: dict[str, dict[str, Any]] = {}
        for ra, rb in ROLE_PAIRS:
            key = f"{ra}_over_{rb}"
            eq_key = f"{ra}_vs_{rb}"
            if not semantic_equiv[eq_key]["equivalent"]:
                comparisons[key] = {
                    "numerator": ra,
                    "denominator": rb,
                    "comparable": False,
                    "skipped_reason": "non_equivalent_semantics",
                    "median_ratio": None,
                    "ci95_low": None,
                    "ci95_high": None,
                }
            else:
                xs = [r["wall_s"] for r in sorted(by_role_meas[ra], key=lambda x: x["block"])]
                ys = [r["wall_s"] for r in sorted(by_role_meas[rb], key=lambda x: x["block"])]
                est, lo, hi = bootstrap_ratio_ci(xs, ys)
                comparisons[key] = {
                    "numerator": ra,
                    "denominator": rb,
                    "comparable": True,
                    "skipped_reason": None,
                    "median_ratio": est,
                    "ci95_low": lo,
                    "ci95_high": hi,
                }

        post_load_flags = sum(
            1 for r in case_records if not r["warmup"] and r["load_flagged_post"]
        )
        summary[cname] = {
            "category": case["category"],
            "n_warmups": args.warmups,
            "n_measured_blocks": args.measured_blocks,
            "oracle_pass_all": all(r["oracle_ok"] for r in case_records),
            "post_sample_load_flagged_count": post_load_flags,
            "roles": role_stats,
            "semantic_equivalence": semantic_equiv,
            "comparisons": comparisons,
        }

        sf_w = role_stats["stackfix_wam"]["median_wall_s"]
        dr_w = role_stats["direct_wam"]["median_wall_s"]
        vm_w = role_stats["vm"]["median_wall_s"]
        sf_cmp = comparisons["stackfix_wam_over_direct_wam"]
        vm_cmp = comparisons["vm_over_direct_wam"]
        sf_str = (
            f"{sf_cmp['median_ratio']:.3f}x [{sf_cmp['ci95_low']:.3f}, {sf_cmp['ci95_high']:.3f}]"
            if sf_cmp["comparable"]
            else "SKIP(non-equiv)"
        )
        vm_str = (
            f"{vm_cmp['median_ratio']:.3f}x [{vm_cmp['ci95_low']:.3f}, {vm_cmp['ci95_high']:.3f}]"
            if vm_cmp["comparable"]
            else "SKIP(non-equiv)"
        )
        print(
            f"{cname}: stackfix={sf_w:.4f}s direct={dr_w:.4f}s vm={vm_w:.4f}s | "
            f"sf/direct={sf_str} | vm/direct={vm_str}"
        )

    # Generate markdown report
    md_lines = [
        f"# Matched 3-Role Benchmark Report (`{run_id}`)",
        "",
        f"- **Pinned Rev**: `{PINNED_GIT_REV}`",
        f"- **Protocol**: `taskset -c {args.taskset_cpu}`, `herdr-heavy` active=`{herdr_info['active']}`, "
        f"`{args.warmups}` warmup + `{args.measured_blocks}` measured balanced blocks (all 6 permutations x {args.measured_blocks // 6}), "
        f"`timeout={args.timeout_s}s`, `load_gate < {args.max_load1}`",
        f"- **CPU / Governor**: `{cpu_info['model']}` (`governors={cpu_info['governors']}`)",
        f"- **Binaries**:",
        f"  - `vm`: `{bin_provenance_start['vm']['path']}` (`sha256: {bin_provenance_start['vm']['sha256']}`)",
        f"  - `stackfix_wam`: `{bin_provenance_start['stackfix_wam']['path']}` (`sha256: {bin_provenance_start['stackfix_wam']['sha256']}`)",
        f"  - `direct_wam`: `{bin_provenance_start['direct_wam']['path']}` (`sha256: {bin_provenance_start['direct_wam']['sha256']}`)",
        "",
        "## Timings & Semantic Equivalence",
        "",
        "| Case | `stackfix_wam` Med (s) | `direct_wam` Med (s) | `vm` Med (s) | `stackfix / direct` [95% CI] | `vm / direct` [95% CI] | Semantic Equiv (`sf=dr`, `vm=dr`) | RSS (KB) `sf / dr / vm` |",
        "|---|---:|---:|---:|---|---|---|---:|",
    ]
    for cname, s in summary.items():
        rs = s["roles"]
        cmps = s["comparisons"]
        eq = s["semantic_equivalence"]
        sf_cmp = cmps["stackfix_wam_over_direct_wam"]
        vm_cmp = cmps["vm_over_direct_wam"]
        sf_txt = (
            f"`{sf_cmp['median_ratio']:.3f}x` `[{sf_cmp['ci95_low']:.3f}, {sf_cmp['ci95_high']:.3f}]`"
            if sf_cmp["comparable"]
            else "N/A (non-equivalent semantics)"
        )
        vm_txt = (
            f"`{vm_cmp['median_ratio']:.3f}x` `[{vm_cmp['ci95_low']:.3f}, {vm_cmp['ci95_high']:.3f}]`"
            if vm_cmp["comparable"]
            else "N/A (non-equivalent semantics)"
        )
        eq_txt = f"`{eq['stackfix_wam_vs_direct_wam']['equivalent']}` / `{eq['vm_vs_direct_wam']['equivalent']}`"
        rss_txt = (
            f"`{rs['stackfix_wam']['median_rss_kb']:.0f}` / "
            f"`{rs['direct_wam']['median_rss_kb']:.0f}` / "
            f"`{rs['vm']['median_rss_kb']:.0f}`"
        )
        md_lines.append(
            f"| `{cname}` | {rs['stackfix_wam']['median_wall_s']:.4f} | "
            f"{rs['direct_wam']['median_wall_s']:.4f} | {rs['vm']['median_wall_s']:.4f} | "
            f"{sf_txt} | {vm_txt} | {eq_txt} | {rss_txt} |"
        )
    md_lines.append("")
    (out_dir / "report.md").write_text("\n".join(md_lines) + "\n", encoding="utf-8")

    rc = finalize_provenance_and_exit(abort_exit_code)
    print(f"Wrote artifacts to {out_dir}")
    return rc


if __name__ == "__main__":
    raise SystemExit(main())
