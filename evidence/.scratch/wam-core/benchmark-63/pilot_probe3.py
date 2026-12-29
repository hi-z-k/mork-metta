#!/usr/bin/env python3
"""Third pilot: WAM foldall cliff, fibsmart/factorial near-limit, edge cases, and pilot variability."""

import os
import statistics
import subprocess
import time
from pathlib import Path

BIN = Path("/bench/bin/mork-metta")
REPO = Path("/repo")
PILOT_DIR = Path("/bench/pilot_inputs3")
PILOT_DIR.mkdir(parents=True, exist_ok=True)


def run_one(backend: str, path: Path, cap_s: int = 10) -> tuple[int, float, float, int, str]:
    cmd = ["taskset", "-c", "0", "timeout", str(cap_s), str(BIN)]
    if backend == "wam":
        cmd.append("--wam")
    cmd.append(str(path))
    t0 = time.monotonic()
    with subprocess.Popen(cmd, cwd=REPO, stdout=subprocess.PIPE, stderr=subprocess.PIPE) as p:
        _, status, usage = os.wait4(p.pid, 0)
        rc = os.waitstatus_to_exitcode(status)
        out = p.stdout.read().decode("utf-8", errors="replace").strip()
        err = p.stderr.read().decode("utf-8", errors="replace").strip()
    wall = time.monotonic() - t0
    cpu = usage.ru_utime + usage.ru_stime
    rss = usage.ru_maxrss
    preview = out.replace("\n", " | ")[:70] if out else f"<EMPTY rc={rc} err={err[:50]}>"
    return rc, wall, cpu, rss, preview


def gen_fibsmart(n: int) -> str:
    return (
        "(= (fib-tr $n $a $b) (if (== $n 0) $a (fib-tr (- $n 1) $b (+ $a $b))))\n"
        "(= (fib $n) (fib-tr $n 0 1))\n"
        f"!(fib {n})\n"
    )


def gen_factorial(n: int) -> str:
    return (
        "(= (facF $n) (if (== $n 0) 1 (* $n (facF (- $n 1)))))\n"
        f"!(facF {n})\n"
    )


def gen_foldallmatch(k: int) -> str:
    lines = [f"(kb {i} {i % 100})" for i in range(1, k + 1)]
    lines.append("!(foldall + (match &self (kb $n $m) (+ $n 1)) 0)")
    return "\n".join(lines) + "\n"


def gen_foldallspacecount(k: int) -> str:
    lines = [f"(foo {i} {i % 100})" for i in range(1, k + 1)]
    lines.extend([
        "(= (countitem) (let $x (match &self (foo $1 $2) (foo $1 $2)) 1))",
        "(= (merge $a $b) (+ $a $b))",
        "!(foldall merge (countitem) 0)",
    ])
    return "\n".join(lines) + "\n"


def gen_permutations(m: int) -> str:
    neqs = [f"({a} != {b})" for a in range(1, m + 1) for b in range(1, m + 1) if a != b]
    vars_list = [f"$_" + str(i) for i in range(1, m + 1)]
    vars_str = " ".join(vars_list)
    e_facts = [
        f"(E {vars_str} {pos} ({' '.join(vars_list[:pos-1] + ['___'] + vars_list[pos-1:])}))"
        for pos in range(1, m + 2)
    ]
    clauses = ["($_1 != $_2)"]
    for j in range(3, m + 1):
        clauses.append(f"($_" + str(j - 1) + f" != $_" + str(j) + ")")
        for prev in range(j - 2, 0, -1):
            clauses.append(f"($_" + str(j) + f" != $_" + str(prev) + ")")
    body = "\n                                   ".join(clauses)
    lines = [" ".join(neqs)] + e_facts + [
        "!(length (collapse (match &self\n"
        f"                                (, {body}\n"
        f"                                   (E {vars_str} $x $state))\n"
        "                                (state1 $state))))"
    ]
    return "\n".join(lines) + "\n"


def main():
    cases = [
        ("fibsmart_150000", gen_fibsmart(150000)),
        ("factorial_25000", gen_factorial(25000)),
        ("factorial_50000", gen_factorial(50000)),
        ("foldallmatch_15000", gen_foldallmatch(15000)),
        ("foldallmatch_20000", gen_foldallmatch(20000)),
        ("foldallspacecount_15000", gen_foldallspacecount(15000)),
        ("foldallspacecount_20000", gen_foldallspacecount(20000)),
        ("permutations_5", gen_permutations(5)),
        ("edge_dup_clauses", "(= (dup a) 7)\n(= (dup b) 7)\n(= (dup c) 8)\n!(collapse (dup $x))\n"),
        ("edge_named_space_sym", "!(add-atom &mysp (k 1))\n!(add-atom &mysp (k 2))\n!(collapse (match &mysp (k $x) $x))\n"),
        ("comp_py_sqrt", "(= (imp $n) (py-call (importlib.import_module $n)))\n(= (ga $o $a) (py-call (getattr $o $a)))\n(= (ap1 $f $x) (py-call ($f $x)))\n!(ap1 (ga (imp math) sqrt) 16)\n"),
        ("comp_prolog_tp", "!(progn (translatePredicate (is $x 2)) (translatePredicate (+ $x 40 $z)) $z)\n"),
    ]

    print("=== Threshold & Edge Probes ===")
    paths = {}
    for name, src in cases:
        fpath = PILOT_DIR / f"{name}.metta"
        fpath.write_text(src)
        paths[name] = fpath
        for backend in ("vm", "wam"):
            rc, wall, cpu, rss, prev = run_one(backend, fpath, cap_s=10)
            print(f"{name:<28} {backend:<4} {rc:>3} {wall:>8.4f} {cpu:>8.4f} {rss:>9}  {prev}", flush=True)

    print("\n=== Pilot Variability (5 alternating pairs, after 1 warmup) ===")
    var_cases = [
        ("fibsmart_50000", PILOT_DIR / "fibsmart_50000.metta"),
        ("foldallmatch_10000", Path("/bench/pilot_inputs/foldallmatch_10000_broad.metta")),
        ("peano_50", Path("/bench/pilot_inputs/peano_50.metta")),
        ("scale_10000", Path("/bench/pilot_inputs/scale_10000.metta")),
    ]
    for b in ("vm", "wam"):
        run_one(b, var_cases[0][1], cap_s=10)
    for cname, fpath in var_cases:
        vm_w, wam_w, ratios = [], [], []
        for p in range(1, 6):
            order = ("vm", "wam") if p % 2 == 1 else ("wam", "vm")
            res = {}
            for b in order:
                rc, wall, cpu, rss, _ = run_one(b, fpath, cap_s=10)
                res[b] = (rc, wall)
            vm_w.append(res["vm"][1])
            wam_w.append(res["wam"][1])
            ratios.append(res["vm"][1] / res["wam"][1])
        for label, vals in (("vm_s", vm_w), ("wam_s", wam_w), ("vm/wam", ratios)):
            med = statistics.median(vals)
            mean = statistics.mean(vals)
            sd = statistics.stdev(vals)
            cv = (sd / mean * 100.0) if mean else 0.0
            print(f"{cname:<20} {label:<7} med={med:.4f} sd={sd:.4f} cv={cv:.2f}% vals={[round(v,4) for v in vals]}")


if __name__ == "__main__":
    main()
