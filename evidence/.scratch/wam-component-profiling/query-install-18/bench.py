#!/usr/bin/env python3
"""Matched benchmark harness for Ticket 18 (query install / invocation / reuse).

Follows .scratch/wam-component-profiling/PERFORMANCE-GUIDE.md:
- Balanced order-rotated blocks across roles (e.g. baseline_wam, candidate_wam, vm)
- At least 10 measured blocks (+1 warmup) per case
- Host load check (< 2.0) before each block
- taskset -c 0 pinning + wait4 CPU/RSS accounting
- Independent exact stdout oracle verification on every sample
- Paired block bootstrap 95% CI on ratios (baseline_wam/candidate, vm/candidate)
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import random
import resource
import statistics
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path


def sha256_file(p: Path) -> str:
    h = hashlib.sha256()
    with p.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def build_cases(out_inputs: Path) -> dict[str, dict]:
    out_inputs.mkdir(parents=True, exist_ok=True)
    cases: dict[str, dict] = {}

    def add_case(name: str, metta_lines: list[str], expected_vals: list[str], category: str):
        path = out_inputs / f"{name}.metta"
        path.write_text("\n".join(metta_lines) + "\n", encoding="utf-8")
        exp_wam = ("\n".join(f"[{v}]" for v in expected_vals) + "\n").encode("utf-8") if expected_vals else b""
        exp_vm = ("\n".join(expected_vals) + "\n").encode("utf-8") if expected_vals else b""
        cases[name] = {
            "name": name,
            "category": category,
            "path": str(path),
            "query_count": len(expected_vals),
            "expected_wam_sha256": hashlib.sha256(exp_wam).hexdigest(),
            "expected_vm_sha256": hashlib.sha256(exp_vm).hexdigest(),
        }

    # 1. Cold startup control
    add_case("cold_const", ["!(+ 1 2)"], ["3"], "control")

    # 2. Identical queries (control only - never used alone for distinct-query claims)
    n_id = 20_000
    add_case(
        "identical_inc_20000",
        ["(= (inc $x) (+ $x 1))"] + ["!(inc 1)" for _ in range(n_id)],
        ["2" for _ in range(n_id)],
        "identical",
    )

    # 3. Same-shape distinct rule calls: inc_rule_20000
    n_inc = 20_000
    add_case(
        "inc_rule_20000",
        ["(= (inc $x) (+ $x 1))"] + [f"!(inc {i})" for i in range(1, n_inc + 1)],
        [str(i + 1) for i in range(1, n_inc + 1)],
        "distinct_rule",
    )

    # 4. Same-shape distinct builtin arithmetic: arith_small_add_10000
    n_add = 10_000
    add_case(
        "arith_small_add_10000",
        [f"!(+ {i} 1000)" for i in range(1, n_add + 1)],
        [str(i + 1000) for i in range(1, n_add + 1)],
        "distinct_arith",
    )

    # 5. Same-shape distinct space match queries: match_kv_2000
    facts = [f"(kv {i} {i * 10})" for i in range(1, 201)]
    qs_match = [f"!(match &self (kv {(i % 200) + 1} $v) $v)" for i in range(2000)]
    exp_match = [str(((i % 200) + 1) * 10) for i in range(2000)]
    add_case("match_kv_2000", facts + qs_match, exp_match, "distinct_match")

    # 6. Unrelated rule calls: 1000 distinct predicates f_1..f_1000
    defs_unrel = [f"(= (f_{i} $x) (+ $x {i}))" for i in range(1, 1001)]
    qs_unrel = [f"!(f_{i} {i})" for i in range(1, 1001)]
    exp_unrel = [str(2 * i) for i in range(1, 1001)]
    add_case("unrelated_rules_1000", defs_unrel + qs_unrel, exp_unrel, "unrelated_rules")

    # 7. Unrelated compound shapes (300 distinct shapes repeated across 1500 queries to exercise eviction)
    # Use varying nesting depth/operators of 300 shapes (exceeding cache size 128)
    defs_shape = ["(= (id $x) $x)"]
    qs_shape = []
    exp_shape = []
    for k in range(1500):
        s = k % 300
        # Create 300 structurally distinct expressions by varying chain of (+ 1 ...) / (id ...)
        depth = (s % 10) + 1
        tag = s // 10
        expr = str(k + 1)
        for d in range(depth):
            if (tag + d) % 3 == 0:
                expr = f"(+ {expr} 1)"
            elif (tag + d) % 3 == 1:
                expr = f"(id {expr})"
            else:
                expr = f"(- {expr} 0)"
        # Compute value
        val = k + 1
        for d in range(depth):
            if (tag + d) % 3 == 0:
                val += 1
        # Wait: ensure all 300 (depth, tag) combinations produce distinct tree shapes!
        # Since 10 depths * 30 tags = 300, add a unique wrapper count of (id ...) if needed:
        # Actually tag in 0..29 uses base-3 digits of (tag+d) which might collide mod 3!
        # Let's encode s uniquely in binary of 9 bits: bit b chooses (+ _ 1) vs (id _)!
        expr = str(k + 1)
        val = k + 1
        for b in range(9):
            if (s >> b) & 1:
                expr = f"(+ {expr} 1)"
                val += 1
            else:
                expr = f"(id {expr})"
        qs_shape.append(f"!{expr}")
        exp_shape.append(str(val))
    add_case("unrelated_shapes_1500", defs_shape + qs_shape, exp_shape, "unrelated_shapes")

    return cases


RESERVED_ARTIFACT_NAMES = ("provenance.json", "samples.jsonl", "summary.json", "inputs", "raw")


def ensure_safe_output_dir(out_dir: Path) -> None:
    out_dir.mkdir(parents=True, exist_ok=True)
    existing = [name for name in RESERVED_ARTIFACT_NAMES if (out_dir / name).exists()]
    if existing:
        raise FileExistsError(
            f"refusing to overwrite existing run artifacts in {out_dir}: {', '.join(existing)}"
        )


def git_info(repo_root: Path) -> dict:
    def run_git(*args: str) -> str | None:
        try:
            r = subprocess.run(
                ["git", "-C", str(repo_root), *args],
                capture_output=True,
                text=True,
                timeout=10,
            )
        except Exception:
            return None
        if r.returncode != 0:
            return None
        return r.stdout.strip()

    head = run_git("rev-parse", "HEAD")
    dirty = run_git("status", "--porcelain")
    toplevel = run_git("rev-parse", "--show-toplevel")
    return {
        "git_head": head,
        "git_dirty": (None if dirty is None else bool(dirty)),
        "git_toplevel": toplevel,
    }


def collect_identity(script_path: Path | None = None) -> dict:
    script = (script_path or Path(__file__)).resolve()
    ident: dict[str, object] = {
        "runner_script": str(script),
        "runner_script_sha256": sha256_file(script),
        "argv": sys.argv[:],
        "cwd": os.getcwd(),
    }
    repo_root = None
    try:
        r = subprocess.run(
            ["git", "-C", str(script.parent), "rev-parse", "--show-toplevel"],
            capture_output=True,
            text=True,
            timeout=10,
        )
        if r.returncode == 0:
            repo_root = Path(r.stdout.strip())
    except Exception:
        repo_root = None
    if repo_root is not None:
        ident.update(git_info(repo_root))
        patch_dir = repo_root / "patches" / "scryer"
        if patch_dir.is_dir():
            patches = []
            for p in sorted(patch_dir.glob("*.patch")):
                patches.append({"name": p.name, "sha256": sha256_file(p)})
            ident["scryer_patches"] = patches
    return ident


def wait_for_low_load(max_load: float = 2.0, max_wait_s: float = 0.0) -> float:
    deadline = time.monotonic() + max_wait_s
    while True:
        l1 = os.getloadavg()[0]
        if l1 < max_load or time.monotonic() >= deadline:
            return l1
        time.sleep(0.5)


def run_sample(cmd: list[str], affinity: int | None, timeout_s: int = 120) -> dict:
    load_before = wait_for_low_load()
    t0 = time.monotonic()

    def preexec():
        if affinity is not None:
            os.sched_setaffinity(0, {affinity})

    proc = subprocess.Popen(
        cmd,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        preexec_fn=preexec,
    )
    timed_out = False
    try:
        stdout_b, stderr_b = proc.communicate(timeout=timeout_s)
        rc = proc.returncode
        ru = None
        # Note: communicate() reaped the child, so use resource.getrusage?
        # Wait: getrusage(RUSAGE_CHILDREN) accumulates! Use wait4 via manual wait instead!
    except subprocess.TimeoutExpired:
        proc.kill()
        stdout_b, stderr_b = proc.communicate()
        rc = -9
        timed_out = True
    wall_s = time.monotonic() - t0
    load_after = os.getloadavg()[0]
    return {
        "rc": rc,
        "timed_out": timed_out,
        "wall_s": wall_s,
        "stdout_sha256": hashlib.sha256(stdout_b).hexdigest(),
        "stdout_len": len(stdout_b),
        "stderr_head": stderr_b[:400].decode("utf-8", errors="replace"),
        "load1_before": load_before,
        "load1_after": load_after,
        "load_flagged": load_before >= 2.0,
    }


def run_sample_wait4(
    cmd: list[str],
    affinity: int | None,
    timeout_s: int = 120,
    load_threshold: float = 2.0,
) -> dict:
    import selectors
    import signal

    load_before = wait_for_low_load(max_load=load_threshold)

    def preexec():
        # New process group so timeout cleanup can kill the full group.
        os.setsid()
        if affinity is not None:
            os.sched_setaffinity(0, {affinity})

    t0 = time.monotonic()
    proc = subprocess.Popen(
        cmd,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        preexec_fn=preexec,
    )
    sel = selectors.DefaultSelector()
    assert proc.stdout is not None and proc.stderr is not None
    # Non-blocking reads so post-kill drain is bounded.
    for pipe in (proc.stdout, proc.stderr):
        os.set_blocking(pipe.fileno(), False)
    sel.register(proc.stdout, selectors.EVENT_READ, "out")
    sel.register(proc.stderr, selectors.EVENT_READ, "err")
    out_chunks: list[bytes] = []
    err_chunks: list[bytes] = []
    timed_out = False
    deadline = t0 + timeout_s

    def _drain_ready() -> None:
        for key in list(sel.get_map().values()):
            while True:
                try:
                    data = os.read(key.fileobj.fileno(), 65536)
                except BlockingIOError:
                    break
                except OSError:
                    data = b""
                if not data:
                    try:
                        sel.unregister(key.fileobj)
                    except Exception:
                        pass
                    break
                if key.data == "out":
                    out_chunks.append(data)
                else:
                    err_chunks.append(data)

    def _kill_process_group() -> None:
        try:
            os.killpg(proc.pid, signal.SIGKILL)
        except ProcessLookupError:
            pass
        except Exception:
            try:
                proc.kill()
            except Exception:
                pass

    status = None
    rusage = None
    while True:
        if time.monotonic() >= deadline:
            timed_out = True
            _kill_process_group()
            # Bounded drain of any bytes already in pipes after kill.
            drain_deadline = time.monotonic() + 2.0
            while sel.get_map() and time.monotonic() < drain_deadline:
                for key, _ in sel.select(timeout=0.05):
                    pass
                _drain_ready()
            _drain_ready()
            break

        if not sel.get_map():
            # Output pipes closed; enforce timeout while waiting for process exit.
            rem = deadline - time.monotonic()
            if rem <= 0:
                timed_out = True
                _kill_process_group()
                break
            try:
                pid, status, rusage = os.wait4(proc.pid, os.WNOHANG)
            except ChildProcessError:
                pid, status, rusage = proc.pid, 0, None
            if pid != 0:
                break
            time.sleep(min(0.05, rem))
            continue

        rem = deadline - time.monotonic()
        for key, _ in sel.select(timeout=min(rem, 0.05)):
            _drain_ready()

    # If we broke due to timeout/pipe-close path without a collected status, reap.
    if status is None or rusage is None:
        reap_deadline = time.monotonic() + 2.0
        while True:
            try:
                pid, status, rusage = os.wait4(proc.pid, os.WNOHANG)
            except ChildProcessError:
                pid, status, rusage = proc.pid, 0, None
            if pid != 0:
                break
            if time.monotonic() >= reap_deadline:
                _kill_process_group()
                try:
                    _, status, rusage = os.wait4(proc.pid, 0)
                except ChildProcessError:
                    status, rusage = 0, None
                break
            time.sleep(0.05)

    sel.close()
    wall_s = time.monotonic() - t0
    proc.stdout.close()
    proc.stderr.close()

    if timed_out:
        rc = -9
    elif os.WIFEXITED(status):
        rc = os.WEXITSTATUS(status)
    elif os.WIFSIGNALED(status):
        rc = -os.WTERMSIG(status)
    else:
        rc = -1
    proc.returncode = rc

    # rusage can be None only in the ChildProcessError fallback; treat as zeros.
    ru_utime = rusage.ru_utime if rusage is not None else 0.0
    ru_stime = rusage.ru_stime if rusage is not None else 0.0
    ru_maxrss = rusage.ru_maxrss if rusage is not None else 0

    stdout_b = b"".join(out_chunks)
    stderr_b = b"".join(err_chunks)
    load_after = os.getloadavg()[0]
    return {
        "rc": rc,
        "timed_out": timed_out,
        "wall_s": wall_s,
        "cpu_user_s": ru_utime,
        "cpu_sys_s": ru_stime,
        "cpu_s": ru_utime + ru_stime,
        "max_rss_kb": ru_maxrss,
        "stdout_sha256": hashlib.sha256(stdout_b).hexdigest(),
        "stdout_len": len(stdout_b),
        "stderr_sha256": hashlib.sha256(stderr_b).hexdigest(),
        "stderr_len": len(stderr_b),
        "stderr_head": stderr_b[:400].decode("utf-8", errors="replace"),
        "load1_before": load_before,
        "load1_after": load_after,
        "load_flagged": load_before >= load_threshold,
        "stdout_bytes": stdout_b,
        "stderr_bytes": stderr_b,
    }


def bootstrap_ratio_ci(a_vals: list[float], b_vals: list[float], n_boot: int = 10_000, seed: int = 42):
    """Paired block bootstrap CI for median(a) / median(b) (or ratio of paired medians)."""
    assert len(a_vals) == len(b_vals) and len(a_vals) > 0
    rng = random.Random(seed)
    n = len(a_vals)
    point = statistics.median(a_vals) / statistics.median(b_vals)
    ratios = []
    for _ in range(n_boot):
        idxs = [rng.randrange(n) for _ in range(n)]
        ma = statistics.median(a_vals[i] for i in idxs)
        mb = statistics.median(b_vals[i] for i in idxs)
        ratios.append(ma / mb)
    ratios.sort()
    lo = ratios[int(0.025 * n_boot)]
    hi = ratios[int(0.975 * n_boot)]
    return {"point": point, "ci95_lo": lo, "ci95_hi": hi}


def save_raw_sample(raw_dir: Path, case_name: str, iteration: int, warmup: bool, role_name: str, stdout_b: bytes, stderr_b: bytes) -> dict[str, str]:
    case_dir = raw_dir / case_name
    case_dir.mkdir(parents=True, exist_ok=True)
    label = "warmup" if warmup else "block"
    base = f"{iteration:02d}-{label}-{role_name}"
    out_path = case_dir / f"{base}.stdout.bin"
    err_path = case_dir / f"{base}.stderr.bin"
    out_path.write_bytes(stdout_b)
    err_path.write_bytes(stderr_b)
    # Store paths relative to the run output dir (raw_dir.parent) when possible.
    run_dir = raw_dir.parent
    def rel(p: Path) -> str:
        try:
            return str(p.relative_to(run_dir))
        except ValueError:
            return str(p)
    return {"stdout_path": rel(out_path), "stderr_path": rel(err_path)}


def summarize_records(records: list[dict], selected: list[str], args: argparse.Namespace, provenance: dict, stop_reason: dict | None) -> dict:
    summary = {"provenance": provenance, "stop_reason": stop_reason, "cases": {}}
    for case_name in selected:
        case_recs = [r for r in records if r["case"] == case_name and not r["warmup"]]
        by_role: dict[str, list[dict]] = {}
        for r in case_recs:
            by_role.setdefault(r["role"], []).append(r)

        role_stats = {}
        for role_name, rs in by_role.items():
            ok_rs = [r for r in rs if r["oracle_ok"]]
            role_stats[role_name] = {
                "ok": len(ok_rs),
                "n": len(rs),
                "wall_median_s": statistics.median(r["wall_s"] for r in ok_rs) if ok_rs else None,
                "wall_min_s": min(r["wall_s"] for r in ok_rs) if ok_rs else None,
                "wall_max_s": max(r["wall_s"] for r in ok_rs) if ok_rs else None,
                "cpu_median_s": statistics.median(r["cpu_s"] for r in ok_rs) if ok_rs else None,
                "rss_median_kb": statistics.median(r["max_rss_kb"] for r in ok_rs) if ok_rs else None,
            }

        ratios = {}
        if args.candidate_bin is not None:
            cand_rs = [r for r in by_role.get(args.candidate_name, []) if r["oracle_ok"]]
            base_rs = [r for r in by_role.get("baseline_wam", []) if r["oracle_ok"]]
            step2_rs = [r for r in by_role.get("step2_wam", []) if r["oracle_ok"]]
            vm_rs = [r for r in by_role.get("vm", []) if r["oracle_ok"]]
            if len(cand_rs) == args.blocks and len(base_rs) == args.blocks:
                ratios["baseline_over_cand_wall"] = bootstrap_ratio_ci(
                    [r["wall_s"] for r in base_rs], [r["wall_s"] for r in cand_rs]
                )
                ratios["baseline_over_cand_cpu"] = bootstrap_ratio_ci(
                    [r["cpu_s"] for r in base_rs], [r["cpu_s"] for r in cand_rs]
                )
            if len(cand_rs) == args.blocks and len(step2_rs) == args.blocks:
                ratios["step2_over_cand_wall"] = bootstrap_ratio_ci(
                    [r["wall_s"] for r in step2_rs], [r["wall_s"] for r in cand_rs]
                )
                ratios["step2_over_cand_cpu"] = bootstrap_ratio_ci(
                    [r["cpu_s"] for r in step2_rs], [r["cpu_s"] for r in cand_rs]
                )
            if len(cand_rs) == args.blocks and len(vm_rs) == args.blocks:
                ratios["vm_over_cand_wall"] = bootstrap_ratio_ci(
                    [r["wall_s"] for r in vm_rs], [r["wall_s"] for r in cand_rs]
                )
                ratios["vm_over_cand_cpu"] = bootstrap_ratio_ci(
                    [r["cpu_s"] for r in vm_rs], [r["cpu_s"] for r in cand_rs]
                )

        summary["cases"][case_name] = {"roles": role_stats, "ratios": ratios}
    return summary


def main(argv: list[str] | None = None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True, type=Path)
    ap.add_argument("--baseline-bin", required=True, type=Path)
    ap.add_argument("--step2-bin", type=Path, default=None)
    ap.add_argument("--candidate-bin", type=Path, default=None)
    ap.add_argument("--candidate-name", default="candidate_wam")
    ap.add_argument("--blocks", type=int, default=10)
    ap.add_argument("--warmups", type=int, default=1)
    ap.add_argument("--affinity", type=int, default=0)
    ap.add_argument("--load-threshold", type=float, default=2.0)
    ap.add_argument("--cases", nargs="*", default=None)
    args = ap.parse_args(argv)

    out_dir: Path = args.out
    ensure_safe_output_dir(out_dir)
    cases = build_cases(out_dir / "inputs")
    selected = args.cases if args.cases else list(cases.keys())

    roles = [
        ("baseline_wam", [str(args.baseline_bin), "--wam"], "expected_wam_sha256"),
        ("vm", [str(args.baseline_bin)], "expected_vm_sha256"),
    ]
    if args.step2_bin is not None:
        roles.append(("step2_wam", [str(args.step2_bin), "--wam"], "expected_wam_sha256"))
    if args.candidate_bin is not None:
        roles.append((args.candidate_name, [str(args.candidate_bin), "--wam"], "expected_wam_sha256"))

    provenance = {
        "utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "baseline_bin": str(args.baseline_bin),
        "baseline_sha256": sha256_file(args.baseline_bin),
        "step2_bin": str(args.step2_bin) if args.step2_bin else None,
        "step2_sha256": sha256_file(args.step2_bin) if args.step2_bin else None,
        "candidate_bin": str(args.candidate_bin) if args.candidate_bin else None,
        "candidate_sha256": sha256_file(args.candidate_bin) if args.candidate_bin else None,
        "blocks": args.blocks,
        "warmups": args.warmups,
        "affinity": args.affinity,
        "load_threshold": args.load_threshold,
        "governor": Path("/sys/devices/system/cpu/cpu0/cpufreq/scaling_governor").read_text().strip()
        if Path("/sys/devices/system/cpu/cpu0/cpufreq/scaling_governor").exists()
        else None,
        "role_order": {
            "policy": "warmup uses offset 0; measured blocks rotate by measured-block index (it - warmups) mod role_count",
            "balanced_when": "blocks % role_count == 0; otherwise offsets are distributed as evenly as possible but one or more leading offsets appear one extra time",
            "bootstrap_note": "ratios use paired bootstrap over same-block samples (median ratio), so block pairing is preserved; residual role-order imbalance remains when block count is not divisible by role count",
        },
        "identity": collect_identity(Path(__file__)),
    }
    (out_dir / "provenance.json").write_text(json.dumps(provenance, indent=2) + "\n")

    samples_path = out_dir / "samples.jsonl"
    raw_dir = out_dir / "raw"
    raw_dir.mkdir(parents=True, exist_ok=True)
    total_iters = args.warmups + args.blocks
    records = []
    stop_reason = None

    with samples_path.open("w", encoding="utf-8") as sf:
        for case_name in selected:
            case = cases[case_name]
            for it in range(total_iters):
                is_warmup = it < args.warmups
                load1 = os.getloadavg()[0]
                if load1 >= args.load_threshold:
                    stop_reason = {
                        "reason": "load_too_high_before_block",
                        "load1": load1,
                        "threshold": args.load_threshold,
                        "case": case_name,
                        "iteration": it,
                        "warmup": is_warmup,
                    }
                    print(
                        f"STOP: load {load1:.2f} >= {args.load_threshold} before case={case_name} it={it} warmup={is_warmup}",
                        file=sys.stderr,
                    )
                    break
                # Rotate role order per measured block to reduce order bias.
                # Warmup uses offset 0; measured blocks rotate by measured index.
                if is_warmup:
                    offset = 0
                else:
                    block_index = it - args.warmups
                    offset = block_index % len(roles)
                ordered_roles = roles[offset:] + roles[:offset]
                for role_name, base_cmd, exp_key in ordered_roles:
                    cmd = base_cmd + [case["path"]]
                    res = run_sample_wait4(cmd, args.affinity, load_threshold=args.load_threshold)
                    stdout_b = res.pop("stdout_bytes")
                    stderr_b = res.pop("stderr_bytes")
                    oracle_ok = (
                        res["rc"] == 0
                        and not res["timed_out"]
                        and res["stdout_sha256"] == case[exp_key]
                    )
                    raw_paths = save_raw_sample(raw_dir, case_name, it, is_warmup, role_name, stdout_b, stderr_b)
                    rec = {
                        "case": case_name,
                        "category": case["category"],
                        "query_count": case["query_count"],
                        "iteration": it,
                        "warmup": is_warmup,
                        "role_order_offset": offset,
                        "role": role_name,
                        "oracle_ok": oracle_ok,
                        **raw_paths,
                        **res,
                    }
                    sf.write(json.dumps(rec) + "\n")
                    sf.flush()
                    records.append(rec)
                    if not oracle_ok:
                        print(
                            f"ORACLE FAIL: case={case_name} role={role_name} it={it} rc={res['rc']} to={res['timed_out']} err={res['stderr_head']}",
                            file=sys.stderr,
                        )
            if stop_reason:
                break

    oracle_failures = sum(1 for r in records if not r.get("oracle_ok", False))
    summary = summarize_records(records, selected, args, provenance, stop_reason)
    summary["oracle_failures"] = oracle_failures
    (out_dir / "summary.json").write_text(json.dumps(summary, indent=2) + "\n")
    print(json.dumps(summary, indent=2))
    if stop_reason is not None:
        return 2
    if oracle_failures:
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
