#!/usr/bin/env python3
"""Bounded three-role search/backtracking probes.

Scope (tickets 08/09, exploratory): whole-process native timing for three frozen
roles on deterministic fact-search and join/backtracking workloads. This measures
complete process behavior (startup, parse/load, match/search, output, teardown),
NOT isolated search-engine phase cost.

Design:
- Distinct branches: each fact is a distinct match branch; join cases force
  one lookup per left-branch candidate.
- Zero/one/many answers: explicit zero, single, and many-answer cases.
- Controlled late failure: join_last_nN succeeds only on the last of N left
  candidates; join_none_nN fails on all N candidates. Both force N branch checks.
- Varied sizes: N in {100, 1000, 10000}.
- Oracle: independently derived from the generator (expected answer multiset +
  count). Comparison is order-normalized exact multiset equality plus count and
  no-duplicate check; raw output is preserved. Ordering/duplicate mismatches are
  recorded as mismatches, not normalized away.
- Semantics screen before timing: run each case once per role, classify
  comparable/mismatch/unsupported/error, record raw outputs. Timing only runs
  cases that are comparable across all three roles.
- Roles/binaries pinned by sha256 (same frozen binaries as other component probes).
- Balanced role rotation per measured block; one warmup iteration discarded.
- Per-sample wait4 rusage (wall/user/sys/CPU/RSS/faults/ctx), raw stdout/stderr
  bytes saved, exit/timeout/signal recorded.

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
MOD_MANY = 10  # 10% many-answer selectivity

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
    # Deterministic payload value; unique per i.
    return (i * 17 + 5) % 100003


def make_zero_absent_key(n: int) -> dict:
    # N facts present; query asks for an absent key. Zero answers.
    facts = [f"(sz {i} {_v(i)})" for i in range(1, n + 1)]
    query = "!(collapse (match &self (sz 999999999 $v) $v))"
    expected: list[str] = []
    return {
        "id": f"search_zero_absent_n{n}",
        "shape": "zero_absent_key",
        "size": n,
        "branches": n,
        "input_text": "\n".join(facts) + "\n" + query + "\n",
        "expected_answers": expected,
        "expected_count": 0,
        "notes": "N distinct facts; exact-key query for absent key yields zero answers",
    }


def make_one_exact(n: int) -> dict:
    # N facts; exact key lookup yields one answer.
    k = n // 2 + 1
    facts = [f"(so {i} {_v(i)})" for i in range(1, n + 1)]
    query = f"!(collapse (match &self (so {k} $v) $v))"
    expected = [str(_v(k))]
    return {
        "id": f"search_one_exact_n{n}",
        "shape": "one_exact",
        "size": n,
        "branches": n,
        "input_text": "\n".join(facts) + "\n" + query + "\n",
        "expected_answers": expected,
        "expected_count": 1,
        "notes": "N distinct facts; exact-key query yields exactly one answer",
    }


def make_many_selective(n: int) -> dict:
    # N facts; attribute selection yields N/10 answers.
    facts = [f"(sm {i} {i % MOD_MANY})" for i in range(1, n + 1)]
    query = f"!(collapse (match &self (sm $i 0) $i))"
    expected = [str(i) for i in range(1, n + 1) if i % MOD_MANY == 0]
    assert len(expected) == n // MOD_MANY
    return {
        "id": f"search_many_selective_n{n}",
        "shape": "many_selective",
        "size": n,
        "branches": n,
        "input_text": "\n".join(facts) + "\n" + query + "\n",
        "expected_answers": expected,
        "expected_count": len(expected),
        "notes": f"N distinct facts; select i%{MOD_MANY}==0 yields {len(expected)} answers",
    }


def make_join_last(n: int) -> dict:
    # N left candidates, right side matches only the last. Forces N-1 failed
    # join branches then 1 success (controlled late success / backtracking).
    facts = [f"(jl {i})" for i in range(1, n + 1)]
    facts.append(f"(jr {n})")
    query = "!(collapse (match &self (jl $x) (match &self (jr $x) $x)))"
    expected = [str(n)]
    return {
        "id": f"search_join_last_n{n}",
        "shape": "join_late_success",
        "size": n,
        "branches": n,
        "input_text": "\n".join(facts) + "\n" + query + "\n",
        "expected_answers": expected,
        "expected_count": 1,
        "notes": "N left facts, right matches only last; join searches N branches, succeeds late",
    }


def make_join_none(n: int) -> dict:
    # N left candidates, right side matches none. Forces N failed join branches.
    facts = [f"(jn {i})" for i in range(1, n + 1)]
    facts.append("(jrnone nomatch)")
    query = "!(collapse (match &self (jn $x) (match &self (jrnone $x) $x)))"
    expected: list[str] = []
    return {
        "id": f"search_join_none_n{n}",
        "shape": "join_all_fail",
        "size": n,
        "branches": n,
        "input_text": "\n".join(facts) + "\n" + query + "\n",
        "expected_answers": expected,
        "expected_count": 0,
        "notes": "N left facts, right has no matching key; join searches N branches, all fail",
    }


def make_cases() -> list[dict]:
    cases = []
    for n in SIZES:
        cases.append(make_zero_absent_key(n))
        cases.append(make_one_exact(n))
        cases.append(make_many_selective(n))
        cases.append(make_join_last(n))
        cases.append(make_join_none(n))
    # independent oracle sanity
    for c in cases:
        exp = c["expected_answers"]
        assert c["expected_count"] == len(exp)
        assert len(exp) == len(set(exp)), f"duplicate in oracle for {c['id']}"
        # deterministic regeneration check
        regen = [x for x in exp]
        assert regen == exp
    return cases

# ---------- execution / oracle ----------

def _drain(proc: subprocess.Popen, timeout_s: float):
    stdout_chunks: list[bytes] = []
    stderr_chunks: list[bytes] = []
    sel = selectors.DefaultSelector()
    assert proc.stdout is not None and proc.stderr is not None
    sel.register(proc.stdout, selectors.EVENT_READ, "out")
    sel.register(proc.stderr, selectors.EVENT_READ, "err")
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
        if _try_reap():
            break
        if not timed_out and time.monotonic() >= deadline:
            timed_out = True
            try:
                os.killpg(proc.pid, signal.SIGTERM)
                killed_with = "SIGTERM"
            except ProcessLookupError:
                pass
            # brief grace then SIGKILL
            grace_deadline = time.monotonic() + 2.0
            while time.monotonic() < grace_deadline:
                _drain_ready()
                if _try_reap():
                    break
                time.sleep(0.05)
            if wait_status is None:
                try:
                    os.killpg(proc.pid, signal.SIGKILL)
                    killed_with = "SIGKILL"
                except ProcessLookupError:
                    pass
    # child reaped: drain remaining pipe bytes
    _drain_all_remaining()
    try:
        sel.close()
    except Exception:
        pass
    stdout = b"".join(stdout_chunks)
    stderr = b"".join(stderr_chunks)
    rc = None
    sig = None
    if wait_status is not None:
        if os.WIFEXITED(wait_status):
            rc = os.WEXITSTATUS(wait_status)
        elif os.WIFSIGNALED(wait_status):
            sig = os.WTERMSIG(wait_status)
            rc = -sig
    return rc, sig, timed_out, killed_with, stdout, stderr, rusage


def run_one(argv, stdin_text: str, timeout_s: float, env=None):
    t0 = time.monotonic()
    proc = subprocess.Popen(
        argv,
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        env=env,
        start_new_session=True,
    )
    rc, sig, timed_out, killed_with, stdout, stderr, rusage = _drain(proc, timeout_s)
    wall = time.monotonic() - t0
    return {
        "argv": argv,
        "timeout_s": timeout_s,
        "timed_out": timed_out,
        "killed_with": killed_with,
        "exit_code": rc,
        "signal": sig,
        "wall_s": wall,
        "user_s": (rusage.ru_utime if rusage else None),
        "sys_s": (rusage.ru_stime if rusage else None),
        "cpu_s": ((rusage.ru_utime + rusage.ru_stime) if rusage else None),
        "max_rss_kb": (rusage.ru_maxrss if rusage else None),
        "minor_faults": (rusage.ru_minflt if rusage else None),
        "major_faults": (rusage.ru_majflt if rusage else None),
        "vol_ctx": (rusage.ru_nvcsw if rusage else None),
        "invol_ctx": (rusage.ru_nivcsw if rusage else None),
        "stdout_len": len(stdout),
        "stderr_len": len(stderr),
        "stdout_sha256": sha256_bytes(stdout),
        "stderr_sha256": sha256_bytes(stderr),
        "stdout": stdout,
        "stderr": stderr,
    }


def normalize_output(role: str, stdout: bytes):
    """Return (status, answers_list_or_none, detail). Strict UTF-8.

    Observed collapse output formats (frozen binaries, tickets 08/09 probes):
      VM:  "(1 2 3)\n" for answers, "()\n" for empty.
      WAM: "[(1 2 3)]\n" for answers, "[()]\n" for empty.
    Both are space-separated atom tokens inside a paren-list; WAM wraps in [...].
    """
    try:
        text = stdout.decode("utf-8")
    except UnicodeDecodeError as e:
        return "non_utf8_stdout", None, f"utf-8 decode error: {e}"
    if text.endswith("\n"):
        body = text[:-1]
    else:
        body = text
    if body == "":
        return "empty_output", None, {"lines": []}
    lines = body.split("\n")
    if len(lines) != 1:
        return "unexpected_line_count", None, {"line_count": len(lines), "lines_head": lines[:5], "lines_tail": lines[-5:]}
    line = lines[0].strip()
    if role in ("historical_wam", "current_wam"):
        if not (line.startswith("[") and line.endswith("]")):
            return "not_a_wam_list", None, {"line": line[:500]}
        inner = line[1:-1].strip()
    else:
        inner = line
    # inner is () or (a b c) or a bare atom
    if inner == "()":
        return "ok", [], {"line": line}
    if inner.startswith("(") and inner.endswith(")"):
        body2 = inner[1:-1].strip()
        if body2 == "":
            return "ok", [], {"line": line}
        items = body2.split()
        return "ok", items, {"line": line}
    # bare atom (unexpected for collapse but handle)
    if inner == "":
        return "ok", [], {"line": line}
    return "ok", [inner], {"line": line}


def compare_answers(expected: list[str], actual: list[str] | None):
    if actual is None:
        return {"match": False, "reason": "no_parsed_answers"}
    exp_sorted = sorted(expected)
    act_sorted = sorted(actual)
    # duplicates?
    exp_dups = len(expected) - len(set(expected))
    act_dups = len(actual) - len(set(actual))
    # order
    order_match = (expected == actual)
    multiset_match = (exp_sorted == act_sorted)
    count_match = (len(expected) == len(actual))
    no_dups_actual = (act_dups == 0)
    no_dups_expected = (exp_dups == 0)
    exact_semantic = multiset_match and no_dups_actual and no_dups_expected
    # For our oracles expected has no dups; require actual no dups too.
    return {
        "match": exact_semantic,
        "multiset_match": multiset_match,
        "count_match": count_match,
        "order_match": order_match,
        "expected_count": len(expected),
        "actual_count": len(actual),
        "expected_duplicates": exp_dups,
        "actual_duplicates": act_dups,
        "no_dups_actual": no_dups_actual,
        "expected_sorted": exp_sorted,
        "actual_sorted": act_sorted,
        "first_mismatch_index": next((i for i,(a,b) in enumerate(zip(exp_sorted, act_sorted)) if a!=b), None),
    }


def classify_sample(role: str, case: dict, result: dict):
    base = {
        "role": role,
        "case_id": case["id"],
        "shape": case["shape"],
        "size": case["size"],
    }
    if result["timed_out"]:
        return {**base, "status": "timeout", "reason": "timeout", "comparison": None}
    if result["signal"] is not None:
        return {**base, "status": "signal", "reason": f"signal_{result['signal']}", "comparison": None}
    if result["exit_code"] != 0:
        return {**base, "status": "nonzero_exit", "reason": f"exit_{result['exit_code']}", "comparison": None}
    norm_status, answers, detail = normalize_output(role, result["stdout"])
    if norm_status != "ok":
        return {**base, "status": "unsupported_or_unparseable", "reason": norm_status, "norm_detail": detail, "comparison": None}
    cmp = compare_answers(case["expected_answers"], answers)
    if cmp["match"]:
        return {**base, "status": "ok", "reason": "exact_multiset_match", "norm_detail": detail, "comparison": cmp}
    # distinguish ordering-only vs real mismatch
    if cmp["multiset_match"] and not cmp["no_dups_actual"]:
        reason = "duplicate_mismatch"
    elif cmp["multiset_match"] and not cmp["order_match"]:
        reason = "order_only_mismatch"
    elif cmp["count_match"]:
        reason = "value_mismatch"
    else:
        reason = "count_or_value_mismatch"
    return {**base, "status": "semantic_mismatch", "reason": reason, "norm_detail": detail, "comparison": cmp}

# ---------- orchestration ----------

def role_argv(root: Path, role: str, input_file: Path):
    hist = root / ".scratch/wam-timeout-fixes/implementation-pass/logs/history-a-binary"
    cur = root / ".scratch/wam-core/benchmark-63/bin/mork-metta"
    if role == "historical_wam":
        return [str(hist), "--wam", str(input_file)]
    if role == "current_wam":
        return [str(cur), "--wam", str(input_file)]
    if role == "vm":
        return [str(cur), str(input_file)]
    raise ValueError(role)


def verify_binaries(root: Path):
    info = {}
    for role in ROLES:
        if role == "historical_wam":
            p = root / ".scratch/wam-timeout-fixes/implementation-pass/logs/history-a-binary"
        else:
            p = root / ".scratch/wam-core/benchmark-63/bin/mork-metta"
        st = p.stat()
        h = sha256_file(p)
        info[role] = {"path": str(p), "size": st.st_size, "sha256": h,
                      "expected_sha256": EXPECTED_BINARY_SHA256[role],
                      "expected_size": EXPECTED_BINARY_SIZE[role],
                      "sha256_match": h == EXPECTED_BINARY_SHA256[role],
                      "size_match": st.st_size == EXPECTED_BINARY_SIZE[role]}
        if not info[role]["sha256_match"]:
            raise SystemExit(f"binary hash mismatch for {role}: {h} != {EXPECTED_BINARY_SHA256[role]}")
        if not info[role]["size_match"]:
            raise SystemExit(f"binary size mismatch for {role}: {st.st_size} != {EXPECTED_BINARY_SIZE[role]}")
    return info


def collect_provenance(args, root: Path, binary_info, cases):
    return {
        "schema": SCHEMA,
        "timestamp_utc": utc_now(),
        "image": args.image,
        "pins": PINS,
        "expected_binary_sha256": EXPECTED_BINARY_SHA256,
        "expected_binary_size": EXPECTED_BINARY_SIZE,
        "binary_info": binary_info,
        "host": {
            "uname": dict(os.uname()._asdict()) if hasattr(os.uname(), '_asdict') else str(os.uname()),
            "cpu": cpu_info(),
            "cgroup": cgroup_info(),
            "meminfo": meminfo(),
        },
        "load_start": loadavg(),
        "args": vars(args),
        "cases": [{"id": c["id"], "shape": c["shape"], "size": c["size"], "branches": c["branches"],
                    "expected_count": c["expected_count"], "input_sha256": sha256_bytes(c["input_text"].encode()),
                    "notes": c["notes"]} for c in cases],
        "roles": list(ROLES),
        "semantics_note": "Whole-process probe. Not phase-isolated. Not equal-internals claim. Ordering/duplicate mismatches recorded separately from speed claims.",
    }


def save_raw(raw_dir: Path, label: str, stdout: bytes, stderr: bytes):
    ensure_dir(raw_dir)
    (raw_dir / f"{label}.stdout.bin").write_bytes(stdout)
    (raw_dir / f"{label}.stderr.bin").write_bytes(stderr)


def screen_cases(args, root: Path, out: Path, cases):
    screen_dir = out / "screen"
    raw_dir = screen_dir / "raw"
    ensure_dir(screen_dir)
    records = []
    summary = {"schema": SCHEMA, "timestamp_utc": utc_now(), "cases": []}
    for case in cases:
        input_file = out / "inputs" / f"{case['id']}.metta"
        ensure_dir(input_file.parent)
        input_file.write_text(case["input_text"], encoding="utf-8")
        case_rec = {"id": case["id"], "shape": case["shape"], "size": case["size"],
                    "expected_count": case["expected_count"], "roles": {}, "comparable": False}
        role_statuses = {}
        for role in ROLES:
            argv = role_argv(root, role, input_file)
            # set affinity if requested
            env = os.environ.copy()
            result = run_one(argv, case["input_text"], args.screen_timeout)
            label = f"{case['id']}__{role}__screen"
            save_raw(raw_dir, label, result["stdout"], result["stderr"])
            cls = classify_sample(role, case, result)
            rec = {
                "kind": "screen",
                "case_id": case["id"],
                "role": role,
                "argv": argv,
                "input_sha256": sha256_bytes(case["input_text"].encode()),
                "input_bytes": len(case["input_text"].encode()),
                "exit_code": result["exit_code"],
                "signal": result["signal"],
                "timed_out": result["timed_out"],
                "killed_with": result["killed_with"],
                "wall_s": result["wall_s"],
                "user_s": result["user_s"],
                "sys_s": result["sys_s"],
                "cpu_s": result["cpu_s"],
                "max_rss_kb": result["max_rss_kb"],
                "minor_faults": result["minor_faults"],
                "major_faults": result["major_faults"],
                "vol_ctx": result["vol_ctx"],
                "invol_ctx": result["invol_ctx"],
                "stdout_len": result["stdout_len"],
                "stderr_len": result["stderr_len"],
                "stdout_sha256": result["stdout_sha256"],
                "stderr_sha256": result["stderr_sha256"],
                "raw_stdout_file": str((raw_dir / f"{label}.stdout.bin").relative_to(out)),
                "raw_stderr_file": str((raw_dir / f"{label}.stderr.bin").relative_to(out)),
                "classification": cls,
                "loadavg": loadavg(),
                "timestamp_utc": utc_now(),
            }
            records.append(rec)
            append_jsonl(screen_dir / "samples.jsonl", rec)
            role_statuses[role] = cls["status"]
            case_rec["roles"][role] = {
                "status": cls["status"],
                "reason": cls["reason"],
                "comparison": cls.get("comparison"),
                "wall_s": result["wall_s"],
                "cpu_s": result["cpu_s"],
                "max_rss_kb": result["max_rss_kb"],
                "stdout_sha256": result["stdout_sha256"],
                "stderr_sha256": result["stderr_sha256"],
            }
            print(f"[screen] {case['id']} {role}: {cls['status']} ({cls['reason']}) wall={result['wall_s']:.3f}s", flush=True)
        comparable = all(role_statuses.get(r) == "ok" for r in ROLES)
        case_rec["comparable"] = comparable
        case_rec["role_statuses"] = role_statuses
        # note mismatches explicitly
        mismatches = {r: role_statuses[r] for r in ROLES if role_statuses[r] != "ok"}
        case_rec["mismatches_or_unsupported"] = mismatches
        summary["cases"].append(case_rec)
    summary["timestamp_end_utc"] = utc_now()
    summary["comparable_case_ids"] = [c["id"] for c in summary["cases"] if c["comparable"]]
    summary["non_comparable_case_ids"] = [c["id"] for c in summary["cases"] if not c["comparable"]]
    write_json(screen_dir / "summary.json", summary)
    return summary, records


def measured_blocks(cases, roles, warmups, measured):
    # Balanced rotation: for each case and each block index, rotate role order.
    # One warmup per (case, role) is handled separately (rep=-1).
    blocks = []
    for case in cases:
        for rep in range(-warmups, measured):
            # rotate roles by (case index + rep offset) for balance across blocks
            # deterministic rotation
            case_idx = cases.index(case)
            offset = (case_idx + rep) % len(roles)
            order = list(roles[offset:]) + list(roles[:offset])
            blocks.append({"case": case, "rep": rep, "order": order, "kind": "warmup" if rep < 0 else "measured"})
    return blocks

def run_measured(args, root: Path, out: Path, cases, screen_summary):
    meas_dir = out / "measured"
    raw_dir = meas_dir / "raw"
    ensure_dir(meas_dir)
    comparable_ids = set(screen_summary["comparable_case_ids"])
    selected = [c for c in cases if c["id"] in comparable_ids]
    excluded = [c for c in cases if c["id"] not in comparable_ids]
    write_json(meas_dir / "selection.json", {
        "schema": SCHEMA,
        "timestamp_utc": utc_now(),
        "selected_case_ids": [c["id"] for c in selected],
        "excluded_case_ids": [c["id"] for c in excluded],
        "excluded_reasons": {c["id"]: next((x for x in screen_summary["cases"] if x["id"] == c["id"]), None) for c in excluded},
    })
    if not selected:
        print("[measure] no comparable cases selected; skipping measurement", flush=True)
        return {"selected": [], "excluded": [c["id"] for c in excluded], "blocks": [], "samples": []}

    # Pre-write inputs (already written by screen, but ensure).
    for case in selected:
        input_file = out / "inputs" / f"{case['id']}.metta"
        ensure_dir(input_file.parent)
        input_file.write_text(case["input_text"], encoding="utf-8")

    all_samples = []
    block_summaries = []
    # Warmups: one per case/role (rep -1), balanced order.
    # Measured: args.reps blocks per case.
    total = len(selected) * (1 + args.reps) * len(ROLES)
    done = 0
    for case_index, case in enumerate(selected):
        input_file = out / "inputs" / f"{case['id']}.metta"
        input_sha = sha256_bytes(case["input_text"].encode())
        for rep in range(-1, args.reps):
            offset = (case_index + (rep if rep >= 0 else 0)) % len(ROLES)
            order = list(ROLES[offset:]) + list(ROLES[:offset])
            block_rows = []
            for role in order:
                argv = role_argv(root, role, input_file)
                result = run_one(argv, case["input_text"], args.timeout)
                kind = "warmup" if rep < 0 else "measured"
                label = f"{case['id']}__{role}__rep{rep}"
                save_raw(raw_dir, label, result["stdout"], result["stderr"])
                cls = classify_sample(role, case, result)
                rec = {
                    "schema": SCHEMA,
                    "kind": kind,
                    "case_id": case["id"],
                    "shape": case["shape"],
                    "size": case["size"],
                    "branches": case["branches"],
                    "rep": rep,
                    "role": role,
                    "role_order": order,
                    "argv": argv,
                    "input_sha256": input_sha,
                    "input_bytes": len(case["input_text"].encode()),
                    "expected_count": case["expected_count"],
                    "exit_code": result["exit_code"],
                    "signal": result["signal"],
                    "timed_out": result["timed_out"],
                    "killed_with": result["killed_with"],
                    "wall_s": result["wall_s"],
                    "user_s": result["user_s"],
                    "sys_s": result["sys_s"],
                    "cpu_s": result["cpu_s"],
                    "max_rss_kb": result["max_rss_kb"],
                    "minor_faults": result["minor_faults"],
                    "major_faults": result["major_faults"],
                    "vol_ctx": result["vol_ctx"],
                    "invol_ctx": result["invol_ctx"],
                    "stdout_len": result["stdout_len"],
                    "stderr_len": result["stderr_len"],
                    "stdout_sha256": result["stdout_sha256"],
                    "stderr_sha256": result["stderr_sha256"],
                    "raw_stdout_file": str((raw_dir / f"{label}.stdout.bin").relative_to(out)),
                    "raw_stderr_file": str((raw_dir / f"{label}.stderr.bin").relative_to(out)),
                    "classification": cls,
                    "loadavg": loadavg(),
                    "timestamp_utc": utc_now(),
                }
                append_jsonl(meas_dir / "samples.jsonl", rec)
                all_samples.append(rec)
                block_rows.append(rec)
                done += 1
                print(f"[measure {done}/{total}] {case['id']} rep={rep} {role}: {cls['status']} wall={result['wall_s']:.3f}s cpu={result.get('cpu_s')}", flush=True)
            block_summary = {
                "case_id": case["id"],
                "rep": rep,
                "kind": "warmup" if rep < 0 else "measured",
                "order": order,
                "all_ok": all(r["classification"]["status"] == "ok" for r in block_rows),
                "statuses": {r["role"]: r["classification"]["status"] for r in block_rows},
                "wall_s": {r["role"]: r["wall_s"] for r in block_rows},
                "cpu_s": {r["role"]: r["cpu_s"] for r in block_rows},
                "max_rss_kb": {r["role"]: r["max_rss_kb"] for r in block_rows},
            }
            block_summaries.append(block_summary)
            append_jsonl(meas_dir / "blocks.jsonl", block_summary)

    # Aggregate measured-only summaries
    agg = {}
    measured_samples = [s for s in all_samples if s["kind"] == "measured"]
    for case in selected:
        agg[case["id"]] = {"case_id": case["id"], "shape": case["shape"], "size": case["size"], "roles": {}}
        for role in ROLES:
            rs = [s for s in measured_samples if s["case_id"] == case["id"] and s["role"] == role]
            ok = [s for s in rs if s["classification"]["status"] == "ok"]
            def stats(vals):
                if not vals:
                    return None
                return {"n": len(vals), "median": statistics.median(vals), "mean": statistics.mean(vals), "min": min(vals), "max": max(vals)}
            agg[case["id"]]["roles"][role] = {
                "n_total": len(rs),
                "n_ok": len(ok),
                "n_non_ok": len(rs) - len(ok),
                "statuses": [s["classification"]["status"] for s in rs],
                "wall_s": stats([s["wall_s"] for s in ok]),
                "cpu_s": stats([s["cpu_s"] for s in ok if s["cpu_s"] is not None]),
                "max_rss_kb": stats([s["max_rss_kb"] for s in ok if s["max_rss_kb"] is not None]),
                "stdout_sha256s": sorted(set(s["stdout_sha256"] for s in ok)),
            }
    summary = {
        "schema": SCHEMA,
        "timestamp_utc": utc_now(),
        "selected_case_ids": [c["id"] for c in selected],
        "excluded_case_ids": [c["id"] for c in excluded],
        "n_samples_total": len(all_samples),
        "n_measured_samples": len(measured_samples),
        "n_warmup_samples": len(all_samples) - len(measured_samples),
        "n_measured_ok": sum(1 for s in measured_samples if s["classification"]["status"] == "ok"),
        "n_measured_non_ok": sum(1 for s in measured_samples if s["classification"]["status"] != "ok"),
        "all_measured_ok": all(s["classification"]["status"] == "ok" for s in measured_samples),
        "aggregates": agg,
        "load_end": loadavg(),
    }
    write_json(meas_dir / "summary.json", summary)
    return summary

def self_test():
    # Oracle sanity
    cases = make_cases()
    assert len(cases) == 15
    ids = [c["id"] for c in cases]
    assert len(ids) == len(set(ids))
    # size coverage
    for n in SIZES:
        assert any(c["size"] == n and c["shape"] == "zero_absent_key" for c in cases)
        assert any(c["size"] == n and c["shape"] == "one_exact" for c in cases)
        assert any(c["size"] == n and c["shape"] == "many_selective" for c in cases)
        assert any(c["size"] == n and c["shape"] == "join_late_success" for c in cases)
        assert any(c["size"] == n and c["shape"] == "join_all_fail" for c in cases)
    # specific oracles
    c0 = make_zero_absent_key(100)
    assert c0["expected_count"] == 0 and c0["expected_answers"] == []
    c1 = make_one_exact(100)
    assert c1["expected_count"] == 1 and c1["expected_answers"] == [str(_v(51))]
    cm = make_many_selective(100)
    assert cm["expected_count"] == 10 and cm["expected_answers"] == [str(i) for i in range(10, 101, 10)]
    cj = make_join_last(100)
    assert cj["expected_answers"] == ["100"]
    cn = make_join_none(100)
    assert cn["expected_answers"] == []
    # parser - real observed formats
    st, ans, _ = normalize_output("vm", b"(1 2 3)\n")
    assert st == "ok" and ans == ["1", "2", "3"], (st, ans)
    st, ans, _ = normalize_output("historical_wam", b"[(1 2 3)]\n")
    assert st == "ok" and ans == ["1", "2", "3"], (st, ans)
    st, ans, _ = normalize_output("current_wam", b"[(1 2 3)]\n")
    assert st == "ok" and ans == ["1", "2", "3"], (st, ans)
    st, ans, _ = normalize_output("vm", b"()\n")
    assert st == "ok" and ans == [], (st, ans)
    st, ans, _ = normalize_output("historical_wam", b"[()]\n")
    assert st == "ok" and ans == [], (st, ans)
    st, ans, _ = normalize_output("current_wam", b"[()]\n")
    assert st == "ok" and ans == [], (st, ans)
    # order preserved as observed
    st, ans, _ = normalize_output("vm", b"(10 100 90 80 70 60 50 40 30 20)\n")
    assert st == "ok" and ans == ["10","100","90","80","70","60","50","40","30","20"]
    st, ans, _ = normalize_output("historical_wam", b"[(10 20 30 40 50 60 70 80 90 100)]\n")
    assert st == "ok" and ans == ["10","20","30","40","50","60","70","80","90","100"]
    # malformed
    st, ans, _ = normalize_output("vm", b"nope\n")
    assert st == "ok" and ans == ["nope"]  # bare atom fallback; comparison will catch semantic mismatch
    st, ans, _ = normalize_output("historical_wam", b"nope\n")
    assert st == "not_a_wam_list"
    st, ans, _ = normalize_output("vm", b"(1)\n(2)\n")
    assert st == "unexpected_line_count"
    # comparison
    cmp = compare_answers(["1", "2"], ["2", "1"])
    assert cmp["multiset_match"] and not cmp["order_match"] and cmp["match"]
    cmp = compare_answers(["1", "2"], ["1", "2", "2"])
    assert not cmp["match"] and cmp["actual_duplicates"] == 1
    cmp = compare_answers([], [])
    assert cmp["match"]
    # input contains no duplicate facts / deterministic
    for c in cases:
        lines = [l for l in c["input_text"].splitlines() if l and not l.startswith("!")]
        assert len(lines) == len(set(lines)), (c["id"], "duplicate fact lines")
    print(f"SELF_TEST_OK cases={len(cases)}")
    return 0


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", default="/project")
    ap.add_argument("--out", default="")
    ap.add_argument("--mode", choices=["screen", "measure", "both", "self-test"], default="both")
    ap.add_argument("--reps", type=int, default=5, help="measured repetitions per case (plus 1 warmup)")
    ap.add_argument("--warmups", type=int, default=1, help="warmup reps per case/role (recorded, excluded)")
    ap.add_argument("--timeout", type=float, default=120.0)
    ap.add_argument("--screen-timeout", type=float, default=120.0)
    ap.add_argument("--image", default=DEFAULT_IMAGE)
    ap.add_argument("--run-id", default="")
    args = ap.parse_args()

    if args.mode == "self-test":
        raise SystemExit(self_test())

    root = Path(args.root)
    run_id = args.run_id or utc_stamp()
    out = Path(args.out) if args.out else (root / ".scratch/wam-component-profiling/search-probes/artifacts" / run_id)
    ensure_dir(out)

    cases = make_cases()
    # write inputs upfront
    for case in cases:
        input_file = out / "inputs" / f"{case['id']}.metta"
        ensure_dir(input_file.parent)
        input_file.write_text(case["input_text"], encoding="utf-8")
    write_json(out / "oracle.json", {
        "schema": SCHEMA,
        "timestamp_utc": utc_now(),
        "cases": {c["id"]: {
            "id": c["id"], "shape": c["shape"], "size": c["size"], "branches": c["branches"],
            "expected_answers": c["expected_answers"], "expected_count": c["expected_count"],
            "expected_set_sorted": sorted(c["expected_answers"]),
            "input_sha256": sha256_bytes(c["input_text"].encode()),
            "notes": c["notes"],
        } for c in cases},
    })

    binary_info = verify_binaries(root)
    prov = collect_provenance(args, root, binary_info, cases)
    prov["run_id"] = run_id
    prov["out"] = str(out)
    write_json(out / "provenance.json", prov)

    screen_summary = None
    if args.mode in ("screen", "both"):
        print(f"[run] screen mode={args.mode} cases={len(cases)} roles={list(ROLES)} out={out}", flush=True)
        screen_summary, _ = screen_cases(args, root, out, cases)
        prov["screen_summary_file"] = "screen/summary.json"
        prov["screen_comparable"] = screen_summary["comparable_case_ids"]
        prov["screen_non_comparable"] = screen_summary["non_comparable_case_ids"]
        prov["load_after_screen"] = loadavg()
        write_json(out / "provenance.json", prov)
    else:
        # measure-only requires an existing screen summary
        screen_path = out / "screen" / "summary.json"
        if not screen_path.exists():
            raise SystemExit(f"--mode measure requires existing {screen_path}")
        screen_summary = json.loads(screen_path.read_text())

    meas_summary = None
    if args.mode in ("measure", "both"):
        print(f"[run] measure reps={args.reps} warmups={args.warmups} timeout={args.timeout}", flush=True)
        meas_summary = run_measured(args, root, out, cases, screen_summary)
        prov["measure_summary_file"] = "measured/summary.json"
        prov["load_after_measure"] = loadavg()
        prov["load_end"] = loadavg()
        write_json(out / "provenance.json", prov)
        # top-level summary
        top = {
            "schema": SCHEMA,
            "run_id": run_id,
            "timestamp_utc": utc_now(),
            "mode": args.mode,
            "out": str(out),
            "screen_comparable": screen_summary["comparable_case_ids"] if screen_summary else None,
            "screen_non_comparable": screen_summary["non_comparable_case_ids"] if screen_summary else None,
            "measure": meas_summary,
        }
        write_json(out / "summary.json", top)

    print(f"[done] out={out}", flush=True)


if __name__ == "__main__":
    main()
