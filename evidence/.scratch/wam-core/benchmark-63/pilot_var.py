#!/usr/bin/env python3
"""Quick pilot check: file-backed stdout for factorial_25000/50000 + real 5-pair variability."""

import os
import statistics
import subprocess
import time
from pathlib import Path

BIN = Path("/bench/bin/mork-metta")
REPO = Path("/repo")
TMP_OUT = Path("/bench/pilot_tmp")
TMP_OUT.mkdir(parents=True, exist_ok=True)


def run_one(backend: str, path: Path, tag: str, cap_s: int = 10) -> tuple[int, float, float, int, int]:
    cmd = ["taskset", "-c", "0", "timeout", str(cap_s), str(BIN)]
    if backend == "wam":
        cmd.append("--wam")
    cmd.append(str(path))
    so_path = TMP_OUT / f"{tag}.out"
    se_path = TMP_OUT / f"{tag}.err"
    t0 = time.monotonic()
    with so_path.open("wb") as so, se_path.open("wb") as se:
        with subprocess.Popen(cmd, cwd=REPO, stdout=so, stderr=se) as p:
            _, status, usage = os.wait4(p.pid, 0)
            rc = os.waitstatus_to_exitcode(status)
    wall = time.monotonic() - t0
    cpu = usage.ru_utime + usage.ru_stime
    rss = usage.ru_maxrss
    out_bytes = so_path.stat().st_size
    return rc, wall, cpu, rss, out_bytes


def main():
    print("=== File-backed stdout factorial check ===")
    for name in ("factorial_25000", "factorial_50000"):
        fpath = Path(f"/bench/pilot_inputs2/{name}.metta")
        for b in ("vm", "wam"):
            rc, wall, cpu, rss, ob = run_one(b, fpath, f"{name}_{b}", cap_s=15)
            print(f"{name:<20} {b:<4} rc={rc:>3} wall={wall:.4f}s cpu={cpu:.4f}s rss={rss}KiB bytes={ob}")

    print("\n=== Pilot Variability (5 alternating pairs, file-backed) ===")
    var_cases = [
        ("fibsmart_50000", Path("/bench/pilot_inputs2/fibsmart_50000.metta")),
        ("factorial_12000", Path("/bench/pilot_inputs2/factorial_12000.metta")),
        ("foldallmatch_10000", Path("/bench/pilot_inputs/foldallmatch_10000_broad.metta")),
        ("peano_50", Path("/bench/pilot_inputs/peano_50.metta")),
        ("scale_10000", Path("/bench/pilot_inputs/scale_10000.metta")),
    ]
    for b in ("vm", "wam"):
        run_one(b, var_cases[0][1], f"warmup_{b}", cap_s=10)
    for cname, fpath in var_cases:
        assert fpath.is_file(), f"Missing {fpath}"
        vm_w, wam_w, ratios = [], [], []
        for p in range(1, 6):
            order = ("vm", "wam") if p % 2 == 1 else ("wam", "vm")
            res = {}
            for b in order:
                rc, wall, cpu, rss, ob = run_one(b, fpath, f"{cname}_p{p}_{b}", cap_s=10)
                assert rc == 0, f"{cname} {b} failed rc={rc}"
                res[b] = wall
            vm_w.append(res["vm"])
            wam_w.append(res["wam"])
            ratios.append(res["vm"] / res["wam"])
        for label, vals in (("vm_s", vm_w), ("wam_s", wam_w), ("vm/wam", ratios)):
            med = statistics.median(vals)
            mean = statistics.mean(vals)
            sd = statistics.stdev(vals)
            cv = (sd / mean * 100.0) if mean else 0.0
            print(f"{cname:<20} {label:<7} med={med:.4f} sd={sd:.4f} cv={cv:.2f}% vals={[round(v,4) for v in vals]}")


if __name__ == "__main__":
    main()
