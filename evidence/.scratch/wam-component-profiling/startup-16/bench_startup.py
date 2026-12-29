#!/usr/bin/env python3
"""Matched 3-way benchmark harness for Ticket 16 (Embedded Core Startup).

Roles:
- vm:           unchanged pinned eec065f VM (`mork-metta-baseline`)
- baseline_wam: unchanged pinned eec065f MORK-WAM (`mork-metta-baseline --wam`)
- cand_wam:     Ticket 16 candidate MORK-WAM (`mork-metta-cand --wam`)

Measures:
- Cold process exit wall time (`wall_s`)
- Time to first stdout answer line (`first_answer_s`, via non-blocking pipe read)
- Child peak RSS (`max_rss_kb`, via `os.wait4`)
- Raw stdout/stderr preservation + SHA-256 verification + strict oracle checks
- Exact balanced 6-permutation block rotation (default: 1 warmup + 12 measured blocks)
- Enforced `load1 < 2.0` gate before every block
"""
from __future__ import annotations

import argparse
import hashlib
import itertools
import json
import os
import platform
import random
import selectors
import signal
import statistics
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

ROOT = Path("/home/hi-z-k/Projects/mork-metta")
STARTUP_DIR = ROOT / ".scratch/wam-component-profiling/startup-16"

DEFAULT_BASE_BIN = STARTUP_DIR / "bin/mork-metta-baseline"
DEFAULT_CAND_BIN = STARTUP_DIR / "bin/mork-metta-cand"

ROLE_NAMES = ["vm", "baseline_wam", "cand_wam"]
ROLE_PERMUTATIONS: list[tuple[str, ...]] = list(itertools.permutations(ROLE_NAMES))

CASES: dict[str, dict[str, Any]] = {
    "cold_empty": {
        "path": ROOT / ".scratch/wam-component-profiling/phase-instrumentation/inputs/empty.metta",
        "kind": "empty",
    },
    "first_const": {
        "path": ROOT / ".scratch/wam-component-profiling/phase-instrumentation/inputs/one_runnable_const.metta",
        "kind": "single_line",
        "expected_token": "3",
    },
    "collapse_basic": {
        "path": STARTUP_DIR / "inputs/collapse_basic.metta",
        "kind": "single_line",
        "expected_token": "(1 2 3)",
    },
    "countdown_5000": {
        "path": STARTUP_DIR / "inputs/countdown_5000.metta",
        "kind": "single_line",
        "expected_token": "0",
    },
    "inc_rule_20000": {
        "path": ROOT / ".scratch/wam-component-profiling/phase-instrumentation/long-probes/inputs/inc_rule_20000.metta",
        "kind": "inc_20000",
    },
}


def utc_now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def read_text_opt(path: str | Path) -> str | None:
    try:
        return Path(path).read_text(encoding="utf-8").strip()
    except OSError:
        return None


def read_load1() -> float:
    return os.getloadavg()[0]


def wait_for_load_gate(limit: float, max_wait_s: float) -> float:
    deadline = time.monotonic() + max_wait_s
    while True:
        l1 = read_load1()
        if l1 < limit:
            return l1
        if time.monotonic() >= deadline:
            raise RuntimeError(f"load gate tripped: load1={l1:.3f} >= {limit:.3f}")
        time.sleep(2.0)


def check_oracle(case_name: str, role: str, exit_code: int, stdout_text: str, stderr_text: str) -> tuple[bool, str, str]:
    if exit_code != 0:
        return False, "", f"exit_code={exit_code}"
    if stderr_text.strip():
        return False, "", "non_empty_stderr"

    spec = CASES[case_name]
    kind = spec["kind"]
    is_wam = role != "vm"
    lines = [l for l in stdout_text.splitlines()]

    if kind == "empty":
        ok = len(lines) == 0 and stdout_text == ""
        return ok, "", ("ok" if ok else f"unexpected stdout len={len(stdout_text)}")

    if kind == "single_line":
        if len(lines) != 1:
            return False, "", f"expected 1 line, got {len(lines)}"
        raw = lines[0].strip()
        tok = raw[1:-1] if (is_wam and raw.startswith("[") and raw.endswith("]")) else raw
        ok = tok == spec["expected_token"]
        return ok, tok, ("ok" if ok else f"got={tok!r} expected={spec['expected_token']!r}")

    if kind == "inc_20000":
        if len(lines) != 20000:
            return False, "", f"expected 20000 lines, got {len(lines)}"
        for idx, line in enumerate(lines):
            raw = line.strip()
            tok = raw[1:-1] if (is_wam and raw.startswith("[") and raw.endswith("]")) else raw
            if tok != str(idx + 2):
                return False, "", f"mismatch at line {idx}: got={tok!r}"
        return True, "inc_20000_exact", "ok"

    raise ValueError(f"unknown kind {kind}")


def run_invocation(
    case_name: str,
    role: str,
    base_bin: Path,
    cand_bin: Path,
    cpu: str,
    timeout_s: float,
    raw_dir: Path,
    sample_tag: str,
) -> dict[str, Any]:
    input_path = CASES[case_name]["path"]
    if role == "vm":
        cmd = ["taskset", "-c", cpu, str(base_bin), str(input_path)]
    elif role == "baseline_wam":
        cmd = ["taskset", "-c", cpu, str(base_bin), "--wam", str(input_path)]
    elif role == "cand_wam":
        cmd = ["taskset", "-c", cpu, str(cand_bin), "--wam", str(input_path)]
    else:
        raise ValueError(f"unknown role {role}")

    t0 = time.perf_counter()
    proc = subprocess.Popen(
        cmd,
        cwd=str(STARTUP_DIR),
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        start_new_session=True,
    )
    assert proc.stdout is not None and proc.stderr is not None
    os.set_blocking(proc.stdout.fileno(), False)
    os.set_blocking(proc.stderr.fileno(), False)

    sel = selectors.DefaultSelector()
    sel.register(proc.stdout, selectors.EVENT_READ, "stdout")
    sel.register(proc.stderr, selectors.EVENT_READ, "stderr")

    out_chunks: list[bytes] = []
    err_chunks: list[bytes] = []
    first_answer_s: float | None = None
    timed_out = False

    while sel.get_map():
        rem = timeout_s - (time.perf_counter() - t0)
        if rem <= 0:
            timed_out = True
            try:
                os.killpg(proc.pid, signal.SIGKILL)
            except ProcessLookupError:
                pass
            break
        events = sel.select(timeout=min(rem, 0.25))
        for key, _ in events:
            chunk = os.read(key.fd, 65536)
            if not chunk:
                sel.unregister(key.fileobj)
                continue
            if key.data == "stdout":
                out_chunks.append(chunk)
                if first_answer_s is None and b"\n" in chunk:
                    first_answer_s = time.perf_counter() - t0
            else:
                err_chunks.append(chunk)

    sel.close()
    _, status, rusage = os.wait4(proc.pid, 0)
    wall_s = time.perf_counter() - t0
    if os.WIFEXITED(status):
        exit_code = os.WEXITSTATUS(status)
    elif os.WIFSIGNALED(status):
        exit_code = -os.WTERMSIG(status)
    else:
        exit_code = -999

    proc.stdout.close()
    proc.stderr.close()

    stdout_bytes = b"".join(out_chunks)
    stderr_bytes = b"".join(err_chunks)
    stdout_path = raw_dir / "stdout" / f"{sample_tag}.out"
    stderr_path = raw_dir / "stderr" / f"{sample_tag}.err"
    stdout_path.write_bytes(stdout_bytes)
    stderr_path.write_bytes(stderr_bytes)

    stdout_text = stdout_bytes.decode("utf-8", errors="replace")
    stderr_text = stderr_bytes.decode("utf-8", errors="replace")
    oracle_ok, norm_val, oracle_note = check_oracle(
        case_name, role, -1 if timed_out else exit_code, stdout_text, stderr_text
    )

    return {
        "cmd": cmd,
        "timed_out": timed_out,
        "exit_code": exit_code,
        "wall_s": wall_s,
        "first_answer_s": first_answer_s,
        "max_rss_kb": int(rusage.ru_maxrss),
        "user_cpu_s": float(rusage.ru_utime),
        "sys_cpu_s": float(rusage.ru_stime),
        "stdout_sha256": sha256_bytes(stdout_bytes),
        "stderr_sha256": sha256_bytes(stderr_bytes),
        "stdout_file": str(stdout_path.relative_to(raw_dir.parent)),
        "stderr_file": str(stderr_path.relative_to(raw_dir.parent)),
        "oracle_pass": oracle_ok,
        "norm_token": norm_val,
        "oracle_note": oracle_note,
    }


def block_ratio_ci(
    blocks: list[dict[str, float]],
    num_role: str,
    den_role: str,
    n_boot: int = 4000,
    seed: int = 20261216,
) -> dict[str, Any]:
    num_vals = [b[num_role] for b in blocks]
    den_vals = [b[den_role] for b in blocks]
    med_num = statistics.median(num_vals)
    med_den = statistics.median(den_vals)
    point = med_num / med_den
    rng = random.Random(seed)
    n = len(blocks)
    ratios: list[float] = []
    for _ in range(n_boot):
        samp = rng.choices(blocks, k=n)
        rn = statistics.median(s[num_role] for s in samp)
        rd = statistics.median(s[den_role] for s in samp)
        ratios.append(rn / rd)
    ratios.sort()
    lo = ratios[int(0.025 * n_boot)]
    hi = ratios[min(n_boot - 1, int(0.975 * n_boot))]
    return {
        "ratio": point,
        "ci95": [lo, hi],
        "num_median_s": med_num,
        "den_median_s": med_den,
    }


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--base-bin", type=Path, default=DEFAULT_BASE_BIN)
    ap.add_argument("--cand-bin", type=Path, default=DEFAULT_CAND_BIN)
    ap.add_argument("--cpu", default="0")
    ap.add_argument("--blocks", type=int, default=12)
    ap.add_argument("--warmup", type=int, default=1)
    ap.add_argument("--load-limit", type=float, default=2.0)
    ap.add_argument("--wait-load-s", type=float, default=300.0)
    ap.add_argument("--timeout-s", type=float, default=120.0)
    ap.add_argument("--out-dir", type=Path, required=True)
    ap.add_argument("--cases", nargs="+", default=list(CASES.keys()))
    args = ap.parse_args()

    if args.blocks % 6 != 0:
        raise ValueError("--blocks must be a multiple of 6 for exact permutation balance")
    if args.out_dir.exists():
        raise RuntimeError(f"refusing to clobber existing output dir: {args.out_dir}")
    args.out_dir.mkdir(parents=True)
    raw_dir = args.out_dir / "raw"
    (raw_dir / "stdout").mkdir(parents=True)
    (raw_dir / "stderr").mkdir(parents=True)

    provenance = {
        "timestamp_utc": utc_now(),
        "base_bin": str(args.base_bin),
        "base_bin_sha256": sha256_file(args.base_bin),
        "cand_bin": str(args.cand_bin),
        "cand_bin_sha256": sha256_file(args.cand_bin),
        "cpu": args.cpu,
        "governor": read_text_opt(f"/sys/devices/system/cpu/cpu{args.cpu}/cpufreq/scaling_governor"),
        "blocks": args.blocks,
        "warmup": args.warmup,
        "load_limit": args.load_limit,
        "timeout_s": args.timeout_s,
        "inputs": {
            name: {
                "path": str(CASES[name]["path"]),
                "sha256": sha256_file(CASES[name]["path"]),
            }
            for name in args.cases
        },
        "uname": platform.uname()._asdict(),
        "argv": sys.argv,
    }
    (args.out_dir / "provenance.json").write_text(json.dumps(provenance, indent=2) + "\n")

    # Balanced permutation schedule for measured blocks: each of 6 permutations repeated equally.
    rng = random.Random(20261216)
    measured_orders = ROLE_PERMUTATIONS * (args.blocks // 6)
    rng.shuffle(measured_orders)

    samples_path = args.out_dir / "samples.jsonl"
    summary: dict[str, Any] = {"cases": {}, "oracle_pass_all": True}

    with samples_path.open("w", encoding="utf-8") as sf:
        for case_name in args.cases:
            wall_blocks: list[dict[str, float]] = []
            first_blocks: list[dict[str, float]] = []
            rss_by_role: dict[str, list[int]] = {r: [] for r in ROLE_NAMES}
            equiv_base_cand = True
            equiv_vm_cand = True
            all_oracle_ok = True

            total_blocks = args.warmup + args.blocks
            for blk in range(total_blocks):
                is_warmup = blk < args.warmup
                order = ROLE_PERMUTATIONS[0] if is_warmup else measured_orders[blk - args.warmup]
                load1_before = wait_for_load_gate(args.load_limit, args.wait_load_s)

                block_wall: dict[str, float] = {}
                block_first: dict[str, float] = {}
                block_norm: dict[str, str] = {}

                for pos, role in enumerate(order):
                    tag = f"{case_name}_blk{blk:02d}_{role}"
                    res = run_invocation(
                        case_name,
                        role,
                        args.base_bin,
                        args.cand_bin,
                        args.cpu,
                        args.timeout_s,
                        raw_dir,
                        tag,
                    )
                    load1_after = read_load1()
                    rec = {
                        "case": case_name,
                        "block": blk,
                        "is_warmup": is_warmup,
                        "pos": pos,
                        "role": role,
                        "load1_before_block": load1_before,
                        "load1_after_sample": load1_after,
                        **res,
                    }
                    sf.write(json.dumps(rec) + "\n")
                    sf.flush()

                    if not res["oracle_pass"]:
                        all_oracle_ok = False
                        summary["oracle_pass_all"] = False

                    if not is_warmup:
                        block_wall[role] = res["wall_s"]
                        if res["first_answer_s"] is not None:
                            block_first[role] = res["first_answer_s"]
                        rss_by_role[role].append(res["max_rss_kb"])
                        block_norm[role] = res["norm_token"]

                if not is_warmup:
                    wall_blocks.append(block_wall)
                    if len(block_first) == len(ROLE_NAMES):
                        first_blocks.append(block_first)
                    if block_norm.get("baseline_wam") != block_norm.get("cand_wam"):
                        equiv_base_cand = False
                    if block_norm.get("vm") != block_norm.get("cand_wam"):
                        equiv_vm_cand = False

            case_summary: dict[str, Any] = {
                "oracle_pass_all": all_oracle_ok,
                "semantic_equiv_base_cand": equiv_base_cand,
                "semantic_equiv_vm_cand": equiv_vm_cand,
                "wall": {
                    "medians_s": {
                        r: statistics.median(b[r] for b in wall_blocks) for r in ROLE_NAMES
                    },
                    "base_over_cand": block_ratio_ci(wall_blocks, "baseline_wam", "cand_wam"),
                    "vm_over_cand": block_ratio_ci(wall_blocks, "vm", "cand_wam"),
                },
                "rss_median_kb": {
                    r: statistics.median(rss_by_role[r]) for r in ROLE_NAMES
                },
            }
            if len(first_blocks) == len(wall_blocks):
                case_summary["first_answer"] = {
                    "medians_s": {
                        r: statistics.median(b[r] for b in first_blocks) for r in ROLE_NAMES
                    },
                    "base_over_cand": block_ratio_ci(first_blocks, "baseline_wam", "cand_wam"),
                    "vm_over_cand": block_ratio_ci(first_blocks, "vm", "cand_wam"),
                }
            summary["cases"][case_name] = case_summary

    (args.out_dir / "summary.json").write_text(json.dumps(summary, indent=2) + "\n")
    print(f"oracle_pass_all={summary['oracle_pass_all']}")
    for cname, cs in summary["cases"].items():
        w = cs["wall"]
        wm = w["medians_s"]
        wb = w["base_over_cand"]
        wv = w["vm_over_cand"]
        print(
            f"{cname:16s} wall: base={wm['baseline_wam']*1000:7.2f}ms cand={wm['cand_wam']*1000:7.2f}ms "
            f"vm={wm['vm']*1000:7.2f}ms | base/cand={wb['ratio']:.3f}x [{wb['ci95'][0]:.3f},{wb['ci95'][1]:.3f}] "
            f"vm/cand={wv['ratio']:.3f}x [{wv['ci95'][0]:.3f},{wv['ci95'][1]:.3f}]"
        )
        if "first_answer" in cs:
            fa = cs["first_answer"]
            fm = fa["medians_s"]
            fb = fa["base_over_cand"]
            fv = fa["vm_over_cand"]
            print(
                f"{'':16s} 1st : base={fm['baseline_wam']*1000:7.2f}ms cand={fm['cand_wam']*1000:7.2f}ms "
                f"vm={fm['vm']*1000:7.2f}ms | base/cand={fb['ratio']:.3f}x [{fb['ci95'][0]:.3f},{fb['ci95'][1]:.3f}] "
                f"vm/cand={fv['ratio']:.3f}x [{fv['ci95'][0]:.3f},{fv['ci95'][1]:.3f}]"
            )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
