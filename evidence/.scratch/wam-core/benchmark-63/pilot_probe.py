#!/usr/bin/env python3
"""Pilot probe for Ticket 64: find scaling thresholds & edge-case behavior on VM and WAM."""

import hashlib
import os
import subprocess
import sys
import time
from pathlib import Path

BIN = Path("/bench/bin/mork-metta")
REPO = Path("/repo")
PILOT_DIR = Path("/bench/pilot_inputs")
PILOT_DIR.mkdir(parents=True, exist_ok=True)


def gen_fib(n: int) -> str:
    return (
        "(= (fib $N)\n"
        "   (if (< $N 2)\n"
        "       $N\n"
        "       (+ (fib (- $N 1))\n"
        "          (fib (- $N 2)))))\n\n"
        f"!(fib {n})\n"
    )


def gen_fibsmart(n: int) -> str:
    return (
        "(= (fib-tr $n $a $b)\n"
        "   (if (== $n 0)\n"
        "       $a\n"
        "       (fib-tr (- $n 1) $b (+ $a $b))))\n\n"
        "(= (fib $n)\n"
        "   (fib-tr $n 0 1))\n\n"
        f"!(fib {n})\n"
    )


def gen_factorial(n: int) -> str:
    return (
        "(= (facF $n)\n"
        "   (if (== $n 0)\n"
        "       1\n"
        "       (* $n (facF (- $n 1)))))\n\n"
        f"!(facF {n})\n"
    )


def gen_foldallmatch(k: int, mode: str) -> str:
    # mode: "broad" (all k match), "selective" (~1% or >=1 match), "zero" (0 matches)
    lines = [f"(kb {i} {i % 100})" for i in range(1, k + 1)]
    if mode == "broad":
        pat = "(kb $n $m)"
        val = "(+ $n 1)"
    elif mode == "selective":
        pat = "(kb $n 7)"
        val = "(+ $n 1)"
    elif mode == "zero":
        pat = "(kb $n 999)"
        val = "(+ $n 1)"
    else:
        raise ValueError(mode)
    lines.append(f"!(foldall + (match &self {pat} {val}) 0)")
    return "\n".join(lines) + "\n"


def gen_foldallspacecount(k: int, mode: str) -> str:
    lines = [f"(foo {i} {i % 100})" for i in range(1, k + 1)]
    if mode == "broad":
        pat = "(foo $1 $2)"
    elif mode == "selective":
        pat = "(foo $1 7)"
    elif mode == "zero":
        pat = "(foo $1 999)"
    else:
        raise ValueError(mode)
    lines.extend([
        f"(= (countitem) (let $x (match &self {pat} (foo $1 $2)) 1))",
        "(= (merge $a $b) (+ $a $b))",
        "!(foldall merge (countitem) 0)",
    ])
    return "\n".join(lines) + "\n"


def gen_peano(k: int) -> str:
    return (
        "(= (add-atom-no-duplicate $Space $Atom)\n"
        "   (if (== () (collapse (once (match $Space $Atom $Atom))))\n"
        "       (add-atom $Space $Atom)\n"
        "       (empty)))\n\n"
        "(= (expand-once)\n"
        "   (case (match &self (num $t) $t)\n"
        "         (($x (add-atom-no-duplicate &self (num (S $x)))))))\n\n"
        "(= (expandK $n)\n"
        "   (if (== $n 0)\n"
        "       done\n"
        "       (let $temp1 (expand-once)\n"
        "            (expandK (- $n 1)))))\n\n"
        "(= (demo-peano $K)\n"
        "   (let* (($s (add-atom &self (num Z)))\n"
        "          ($g (expandK $K)))\n"
        "         (match &self (num $1) $1)))\n\n"
        f"!(length (collapse (demo-peano {k})))\n"
    )


def gen_permutations(m: int) -> str:
    # Generalize examples/permutations.metta from M=8 to arbitrary M >= 2
    # Wait: M=8 in golden has 8 != facts among 1..8 and 9 E templates of length 9 (8 vars + 1..9)
    neqs = []
    for a in range(1, m + 1):
        for b in range(1, m + 1):
            if a != b:
                neqs.append(f"({a} != {b})")
    vars_list = [f"$_" + str(i) for i in range(1, m + 1)]
    vars_str = " ".join(vars_list)
    e_facts = []
    for pos in range(1, m + 2):
        slots = vars_list[: pos - 1] + ["___"] + vars_list[pos - 1 :]
        e_facts.append(f"(E {vars_str} {pos} ({' '.join(slots)}))")
    neq_clauses = []
    for j in range(2, m + 1):
        for prev in range(j - 1, 0, -1):
            neq_clauses.append(f"(${'_' + str(prev)} != ${'_' + str(j)})" if False else f"($_" + str(prev) + " != $_" + str(j) + ")")
    # Wait: match exact order from permutations.metta: ($_1 != $_2) ($_2 != $_3) ($_3 != $_1) ...
    ordered_neqs = ["($_1 != $_2)"]
    for j in range(3, m + 1):
        for prev in range(j - 1, 0, -1):
            ordered_neqs.append(f"($_" + str(prev) + " != $_" + str(j) + ")")
    # Actually match exact syntax: ($_j-1 != $_j) ($_j != $_prev)...
    lines = [" ".join(neqs)]
    lines.extend(e_facts)
    clauses = ["($_1 != $_2)"]
    for j in range(3, m + 1):
        clauses.append(f"( $_" + str(j - 1) + f" != $_" + str(j) + ")")
        for prev in range(j - 2, 0, -1):
            clauses.append(f"( $_" + str(j) + f" != $_" + str(prev) + ")")
    # cleaner formatting
    clauses = ["($_1 != $_2)"]
    for j in range(3, m + 1):
        clauses.append(f"($_" + str(j - 1) + f" != $_" + str(j) + ")")
        for prev in range(j - 2, 0, -1):
            clauses.append(f"($_" + str(j) + f" != $_" + str(prev) + ")")
    body = "\n                                   ".join(clauses)
    lines.append(
        "!(length (collapse (match &self\n"
        f"                                (, {body}\n"
        f"                                   (E {vars_str} $x $state))\n"
        "                                (state1 $state))))"
    )
    return "\n".join(lines) + "\n"


def gen_scale(k: int) -> str:
    return (
        "(= (addK $K)\n"
        "   (if (== $K 0)\n"
        "       done\n"
        "       (let* (($K10 (% $K 10))\n"
        "              ($t (add-atom &self (r $K $K10))))\n"
        "              (addK (- $K 1)))))\n\n"
        "(= (q-all) (collapse (match &self (r $x $y) (r $x $y))))\n"
        "(= (q-first $a) (collapse (match &self (r $a $y) (r $a $y))))\n"
        "(= (q-second $b) (collapse (match &self (r $x $b) (r $x $b))))\n"
        "(= (q-both $a $b) (collapse (match &self (r $a $b) (r $a $b))))\n"
        "(= (q-rel $r) (collapse (match &self ($r 643 3) ($r 643 3))))\n\n"
        "(= (indexing-demo $K)\n"
        "   (let* (($temp (addK $K))\n"
        "          ($all (q-all))\n"
        "          ($first (q-first 7))\n"
        "          ($second (q-second 3))\n"
        "          ($rel (q-rel r))\n"
        "          ($both (q-both 42 2)))\n"
        "         (all: (length $all) first: (length $first) second: (length $second) rel: (length $rel) both: (length $both))))\n\n"
        f"!(indexing-demo {k})\n"
    )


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
    preview = out.replace("\n", " | ")[:80] if out else f"<ERR:{err[:60]}>"
    return rc, wall, cpu, rss, preview


def main():
    cases = [
        ("fib_15", gen_fib(15)),
        ("fib_25", gen_fib(25)),
        ("fib_30_g", None),  # examples/fib.metta
        ("fib_33", gen_fib(33)),
        ("fib_36", gen_fib(36)),
        ("fibsmart_100_g", None),
        ("fibsmart_2000", gen_fibsmart(2000)),
        ("fibsmart_10000", gen_fibsmart(10000)),
        ("factorial_10_g", None),
        ("factorial_500", gen_factorial(500)),
        ("factorial_2000", gen_factorial(2000)),
        ("foldallmatch_100_broad", gen_foldallmatch(100, "broad")),
        ("foldallmatch_1000_broad", gen_foldallmatch(1000, "broad")),
        ("foldallmatch_1000_sel", gen_foldallmatch(1000, "selective")),
        ("foldallmatch_1000_zero", gen_foldallmatch(1000, "zero")),
        ("foldallmatch_10000_broad", gen_foldallmatch(10000, "broad")),
        ("foldallspacecount_100_broad", gen_foldallspacecount(100, "broad")),
        ("foldallspacecount_1000_broad", gen_foldallspacecount(1000, "broad")),
        ("foldallspacecount_1000_sel", gen_foldallspacecount(1000, "selective")),
        ("foldallspacecount_1000_zero", gen_foldallspacecount(1000, "zero")),
        ("foldallspacecount_10000_broad", gen_foldallspacecount(10000, "broad")),
        ("peano_20", gen_peano(20)),
        ("peano_50", gen_peano(50)),
        ("peano_150", gen_peano(150)),
        ("peano_300_g", None),
        ("permutations_4", gen_permutations(4)),
        ("permutations_6", gen_permutations(6)),
        ("permutations_7", gen_permutations(7)),
        ("permutations_8_g", None),
        ("scale_1000", gen_scale(1000)),
        ("scale_10000", gen_scale(10000)),
        ("scale_50000", gen_scale(50000)),
        ("scale_1000000_g", None),
    ]

    golden_map = {
        "fib_30_g": REPO / "examples/fib.metta",
        "fibsmart_100_g": REPO / "examples/fibsmart.metta",
        "factorial_10_g": REPO / "examples/factorial.metta",
        "peano_300_g": REPO / "examples/peano.metta",
        "permutations_8_g": REPO / "examples/permutations.metta",
        "scale_1000000_g": REPO / "examples/scale.metta",
    }

    print(f"{'case':<32} {'back':<4} {'rc':>3} {'wall_s':>8} {'cpu_s':>8} {'rss_kib':>9}  output")
    for name, src in cases:
        if src is None:
            fpath = golden_map[name]
        else:
            fpath = PILOT_DIR / f"{name}.metta"
            fpath.write_text(src)
        for backend in ("vm", "wam"):
            rc, wall, cpu, rss, prev = run_one(backend, fpath, cap_s=10)
            print(f"{name:<32} {backend:<4} {rc:>3} {wall:>8.4f} {cpu:>8.4f} {rss:>9}  {prev}", flush=True)


if __name__ == "__main__":
    main()
