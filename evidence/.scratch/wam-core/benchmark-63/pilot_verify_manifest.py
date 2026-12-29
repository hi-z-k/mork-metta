#!/usr/bin/env python3
"""Pilot verification of edge + component cases in manifest.json and deliberate wrong-answer checker test."""

import json
import os
import subprocess
import sys
import time
from pathlib import Path

sys.path.insert(0, "/bench")
import checker

MANIFEST = Path("/bench/manifest.json")
OUT_DIR = Path("/bench/pilot_verify_out")
OUT_DIR.mkdir(parents=True, exist_ok=True)


def run_and_check(case: dict, backend: str) -> tuple[bool, str, str, float]:
    cmd = case["commands"][backend]
    so = OUT_DIR / f"{case['id']}_{backend}.out"
    se = OUT_DIR / f"{case['id']}_{backend}.err"
    t0 = time.monotonic()
    with so.open("wb") as o, se.open("wb") as e:
        with subprocess.Popen(cmd, cwd="/repo", stdout=o, stderr=e) as p:
            _, st, _ = os.wait4(p.pid, 0)
            rc = os.waitstatus_to_exitcode(st)
    wall = time.monotonic() - t0
    ok, verdict, detail = checker.check_sample(
        case,
        backend,
        rc,
        so.read_text(errors="replace"),
        se.read_text(errors="replace"),
    )
    return ok, verdict, detail, wall


def main() -> int:
    manifest = json.loads(MANIFEST.read_text())
    target_cats = {"edge", "component"}
    for case in manifest["cases"]:
        if case["category"] not in target_cats:
            continue
        for backend in ("vm", "wam"):
            ok, verdict, detail, wall = run_and_check(case, backend)
            print(f"{case['id']:<32} {backend:<4} {verdict:<8} {wall:>6.3f}s  {detail}", flush=True)

    # Real binary deliberately wrong-answer test: run fib(16)=987 against fib_15 oracle (expected 610)
    wrong_file = OUT_DIR / "deliberately_wrong_fib16.metta"
    wrong_file.write_text("(= (fib $N) (if (< $N 2) $N (+ (fib (- $N 1)) (fib (- $N 2)))))\n!(fib 16)\n")
    fib15_case = next(c for c in manifest["cases"] if c["id"] == "fib_15")
    for backend in ("vm", "wam"):
        cmd = ["taskset", "-c", "0", "timeout", "10", "/bench/bin/mork-metta"] + (["--wam"] if backend == "wam" else []) + [str(wrong_file)]
        so = OUT_DIR / f"wrong_{backend}.out"
        se = OUT_DIR / f"wrong_{backend}.err"
        with so.open("wb") as o, se.open("wb") as e:
            with subprocess.Popen(cmd, cwd="/repo", stdout=o, stderr=e) as p:
                _, st, _ = os.wait4(p.pid, 0)
                rc = os.waitstatus_to_exitcode(st)
        ok, verdict, detail = checker.check_sample(fib15_case, backend, rc, so.read_text(), se.read_text())
        print(f"DELIBERATELY_WRONG_TEST({backend}): ok={ok} verdict={verdict} detail={detail}")
        assert not ok and verdict == "FAIL", "Checker MUST reject deliberately wrong answer!"
    print("DELIBERATELY WRONG ANSWER REJECTION VERIFIED ON REAL BINARY")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
