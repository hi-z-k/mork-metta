#!/usr/bin/env python3
"""Fresh-process startup stage and library-ablation timer for Ticket 16.

Runs under `herdr-heavy`, pinned to one CPU (`taskset -c 0`), enforcing `load1 < 2.0`
before starting each balanced block. Records raw per-sample JSONL, stdout/stderr,
summary medians with 95% bootstrap CIs, and commands/provenance under `startup-16/`.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import platform
import random
import statistics
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

ROOT = Path("/home/hi-z-k/Projects/mork-metta")
STARTUP_DIR = ROOT / ".scratch/wam-component-profiling/startup-16"
PROBE_BIN = STARTUP_DIR / "target/release/startup_probe"


def utc_now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def read_load1() -> float:
    return os.getloadavg()[0]


def read_text_opt(path: str | Path) -> str | None:
    try:
        return Path(path).read_text(encoding="utf-8").strip()
    except OSError:
        return None


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def wait_for_load_gate(limit: float, max_wait_s: float) -> float:
    deadline = time.monotonic() + max_wait_s
    while True:
        l1 = read_load1()
        if l1 < limit:
            return l1
        if time.monotonic() >= deadline:
            raise RuntimeError(f"load gate tripped: load1={l1:.3f} >= {limit:.3f} after waiting {max_wait_s:.0f}s")
        time.sleep(2.0)


def bootstrap_median_ci(values: list[float], n_boot: int = 2000, seed: int = 16) -> tuple[float, float, float]:
    rng = random.Random(seed)
    n = len(values)
    med = statistics.median(values)
    boots = sorted(statistics.median(rng.choices(values, k=n)) for _ in range(n_boot))
    lo = boots[int(0.025 * n_boot)]
    hi = boots[min(n_boot - 1, int(0.975 * n_boot))]
    return med, lo, hi


def run_one(bin_path: Path, mode: str, cpu: str, timeout_s: float = 30.0) -> dict[str, Any]:
    cmd = ["taskset", "-c", cpu, str(bin_path), mode]
    t0 = time.perf_counter()
    proc = subprocess.run(
        cmd,
        cwd=str(STARTUP_DIR),
        capture_output=True,
        timeout=timeout_s,
    )
    elapsed = time.perf_counter() - t0
    return {
        "mode": mode,
        "cmd": cmd,
        "exit_code": proc.returncode,
        "wall_s": elapsed,
        "stdout": proc.stdout.decode("utf-8", errors="replace"),
        "stderr": proc.stderr.decode("utf-8", errors="replace"),
    }


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--bin", type=Path, default=PROBE_BIN)
    ap.add_argument("--cpu", default="0")
    ap.add_argument("--blocks", type=int, default=10)
    ap.add_argument("--warmup", type=int, default=1)
    ap.add_argument("--load-limit", type=float, default=2.0)
    ap.add_argument("--wait-load-s", type=float, default=0.0, help="Seconds to wait for load1 < limit (0 = fail immediately)")
    ap.add_argument("--out-dir", type=Path, required=True)
    ap.add_argument("--modes", nargs="+", required=True)
    args = ap.parse_args()

    if args.out_dir.exists():
        raise RuntimeError(f"refusing to clobber existing output dir: {args.out_dir}")
    args.out_dir.mkdir(parents=True)

    provenance = {
        "timestamp_utc": utc_now(),
        "binary": str(args.bin),
        "binary_sha256": sha256_file(args.bin),
        "cpu": args.cpu,
        "governor": read_text_opt(f"/sys/devices/system/cpu/cpu{args.cpu}/cpufreq/scaling_governor"),
        "blocks": args.blocks,
        "warmup": args.warmup,
        "load_limit": args.load_limit,
        "modes": args.modes,
        "uname": platform.uname()._asdict(),
        "argv": sys.argv,
    }
    (args.out_dir / "provenance.json").write_text(json.dumps(provenance, indent=2) + "\n")

    rng = random.Random(20261216)
    samples_path = args.out_dir / "samples.jsonl"
    by_mode: dict[str, list[float]] = {m: [] for m in args.modes}

    total_blocks = args.warmup + args.blocks
    with samples_path.open("w", encoding="utf-8") as sf:
        for blk in range(total_blocks):
            is_warmup = blk < args.warmup
            load1_before = wait_for_load_gate(args.load_limit, args.wait_load_s)
            order = list(args.modes)
            if blk % 2 == 1:
                order.reverse()
            elif blk > 0:
                rng.shuffle(order)
            for pos, mode in enumerate(order):
                res = run_one(args.bin, mode, args.cpu)
                load1_after = read_load1()
                rec = {
                    "block": blk,
                    "is_warmup": is_warmup,
                    "pos": pos,
                    "load1_before": load1_before,
                    "load1_after": load1_after,
                    **res,
                }
                sf.write(json.dumps(rec) + "\n")
                sf.flush()
                if res["exit_code"] != 0:
                    raise RuntimeError(f"mode {mode} failed with exit {res['exit_code']}: {res['stderr']}")
                if not is_warmup:
                    by_mode[mode].append(res["wall_s"])

    summary: dict[str, Any] = {}
    for mode in args.modes:
        vals = by_mode[mode]
        med, lo, hi = bootstrap_median_ci(vals)
        summary[mode] = {
            "n": len(vals),
            "median_s": med,
            "ci95_s": [lo, hi],
            "min_s": min(vals),
            "max_s": max(vals),
            "mean_s": statistics.mean(vals),
        }
    (args.out_dir / "summary.json").write_text(json.dumps(summary, indent=2) + "\n")
    for mode in args.modes:
        s = summary[mode]
        print(
            f"{mode:32s} med={s['median_s']*1000:7.2f} ms  "
            f"[{s['ci95_s'][0]*1000:7.2f}, {s['ci95_s'][1]*1000:7.2f}]  "
            f"(min={s['min_s']*1000:7.2f}, max={s['max_s']*1000:7.2f})"
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
