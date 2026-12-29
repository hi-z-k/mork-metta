#!/usr/bin/env python3
"""Second pilot: near-limit scaling for fibsmart/factorial/folds/peano/scale + edge cases + component probes."""

import os
import subprocess
import time
from pathlib import Path

BIN = Path("/bench/bin/mork-metta")
REPO = Path("/repo")
PILOT_DIR = Path("/bench/pilot_inputs2")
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


def gen_fib(n: int) -> str:
    return (
        "(= (fib $N) (if (< $N 2) $N (+ (fib (- $N 1)) (fib (- $N 2)))))\n"
        f"!(fib {n})\n"
    )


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


def gen_foldallmatch(k: int, mode: str) -> str:
    lines = [f"(kb {i} {i % 100})" for i in range(1, k + 1)]
    if mode == "broad":
        pat = "(kb $n $m)"
    elif mode == "selective":
        pat = "(kb $n 7)"
    else:
        pat = "(kb $n 999)"
    lines.append(f"!(foldall + (match &self {pat} (+ $n 1)) 0)")
    return "\n".join(lines) + "\n"


def gen_foldallspacecount(k: int, mode: str) -> str:
    lines = [f"(foo {i} {i % 100})" for i in range(1, k + 1)]
    if mode == "broad":
        pat = "(foo $1 $2)"
    elif mode == "selective":
        pat = "(foo $1 7)"
    else:
        pat = "(foo $1 999)"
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
        "       (empty)))\n"
        "(= (expand-once) (case (match &self (num $t) $t) (($x (add-atom-no-duplicate &self (num (S $x)))))))\n"
        "(= (expandK $n) (if (== $n 0) done (let $temp1 (expand-once) (expandK (- $n 1)))))\n"
        "(= (demo-peano $K) (let* (($s (add-atom &self (num Z))) ($g (expandK $K))) (match &self (num $1) $1)))\n"
        f"!(length (collapse (demo-peano {k})))\n"
    )


def gen_scale(k: int) -> str:
    return (
        "(= (addK $K) (if (== $K 0) done (let* (($K10 (% $K 10)) ($t (add-atom &self (r $K $K10)))) (addK (- $K 1)))))\n"
        "(= (q-all) (collapse (match &self (r $x $y) (r $x $y))))\n"
        "(= (q-first $a) (collapse (match &self (r $a $y) (r $a $y))))\n"
        "(= (q-second $b) (collapse (match &self (r $x $b) (r $x $b))))\n"
        "(= (q-both $a $b) (collapse (match &self (r $a $b) (r $a $b))))\n"
        "(= (q-rel $r) (collapse (match &self ($r 643 3) ($r 643 3))))\n"
        "(= (indexing-demo $K) (let* (($temp (addK $K)) ($all (q-all)) ($first (q-first 7)) ($second (q-second 3)) ($rel (q-rel r)) ($both (q-both 42 2))) (all: (length $all) first: (length $first) second: (length $second) rel: (length $rel) both: (length $both))))\n"
        f"!(indexing-demo {k})\n"
    )


def main():
    cases = [
        ("fib_32", gen_fib(32)),
        ("fibsmart_25000", gen_fibsmart(25000)),
        ("fibsmart_50000", gen_fibsmart(50000)),
        ("fibsmart_100000", gen_fibsmart(100000)),
        ("factorial_4000", gen_factorial(4000)),
        ("factorial_8000", gen_factorial(8000)),
        ("factorial_12000", gen_factorial(12000)),
        ("foldallmatch_30000_broad", gen_foldallmatch(30000, "broad")),
        ("foldallmatch_60000_broad", gen_foldallmatch(60000, "broad")),
        ("foldallspacecount_30000_broad", gen_foldallspacecount(30000, "broad")),
        ("foldallspacecount_60000_broad", gen_foldallspacecount(60000, "broad")),
        ("peano_200", gen_peano(200)),
        ("scale_150000", gen_scale(150000)),
        ("scale_200000", gen_scale(200000)),
        # Edge & Component probes
        ("edge_empty_prog", "; empty program\n"),
        ("edge_empty_query", "!(collapse (empty))\n"),
        ("edge_singleton", "(item 42)\n!(collapse (match &self (item $x) $x))\n"),
        ("edge_duplicate_eval", "(= (dup) 7)\n(= (dup) 7)\n(= (dup) 8)\n!(collapse (dup))\n"),
        ("edge_nomatch", "(item 1)\n!(collapse (match &self (item 999) $x))\n"),
        ("edge_ordered_superpose", "!(collapse (superpose (3 1 2 2 5)))\n"),
        ("edge_once_first", "(= (g) 10)\n(= (g) 20)\n!(once (g))\n"),
        ("edge_named_space", "!(let* (($s (new-space)) ($a (add-atom $s (k 1))) ($b (add-atom $s (k 2)))) (collapse (match $s (k $x) $x)))\n"),
        ("edge_expected_parse_fail", "!(+ 1 2\n"),
        ("edge_expected_missing_import", "!(import! &self \"nonexistent_file_xyz.metta\")\n"),
        # Component probes
        ("comp_compile_200_rules", "\n".join([f"(= (r_{i} $x) (+ $x {i}))" for i in range(200)]) + "\n!(r_199 1)\n"),
        ("comp_higher_order_map", "(= (inc $x) (+ $x 1))\n!(map-atom (1 2 3 4 5) inc)\n"),
        ("comp_deep_term_50", "(= (mk $n) (if (== $n 0) z (s (mk (- $n 1)))))\n!(mk 50)\n"),
        ("comp_py_minimal", "!(let $m (py-call (importlib.import_module \"math\")) (py-call (getattr $m \"sqrt\") 16))\n"),
        ("comp_prolog_minimal", "!(import_prolog_function succ)\n!(succ 41 $x)\n"),
    ]
    print(f"{'case':<32} {'back':<4} {'rc':>3} {'wall_s':>8} {'cpu_s':>8} {'rss_kib':>9}  output")
    for name, src in cases:
        fpath = PILOT_DIR / f"{name}.metta"
        fpath.write_text(src)
        for backend in ("vm", "wam"):
            rc, wall, cpu, rss, prev = run_one(backend, fpath, cap_s=10)
            print(f"{name:<32} {backend:<4} {rc:>3} {wall:>8.4f} {cpu:>8.4f} {rss:>9}  {prev}", flush=True)


if __name__ == "__main__":
    main()
