#!/usr/bin/env python3
"""Generate frozen benchmark inputs, independent oracles, balanced pair schedules, and manifest.json."""

from __future__ import annotations

import hashlib
import json
import math
import random
import sys
from pathlib import Path

if hasattr(sys, "set_int_max_str_digits"):
    sys.set_int_max_str_digits(0)

BENCH_DIR = Path("/home/hi-z-k/Projects/mork-metta/.scratch/wam-core/benchmark-63")
INPUTS_DIR = BENCH_DIR / "inputs"
REPO_HOST = Path("/home/hi-z-k/.t3/worktrees/mork-metta/t3-95159cf6-2ea02329b8a41ee8")
REPO_CONT = Path("/repo")
BENCH_CONT = Path("/bench")
BIN_HOST = BENCH_DIR / "bin/mork-metta"
BIN_CONT = Path("/bench/bin/mork-metta")

MANIFEST_SEED = 20261208
SCHEDULE_SEED = 640632026
MAIN_PAIRS = 10  # >= 7, 5 blocks of 2 pairs (5 VM-first, 5 WAM-first)
DIAG_PAIRS = 3   # 120s diagnostic cap cases (kept separate from 10s main matrix)

IMAGE_DIGEST = "localhost/mork-parity@sha256:794a6fce4f471efeafdfa5a1408b145f628fa1d5ad00b84b1b9c7c7027d9487f"
IMAGE_ID = "bd7e7bc9ead05606fc0b066684904e836f6b963ac2fce7ecb4bbb7a5b5e020b7"


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def balanced_schedule(rng: random.Random, n_pairs: int) -> list[str]:
    """Generate balanced VM-first/WAM-first order across independent 2-pair blocks (plus optional remainder)."""
    seq: list[str] = []
    blocks = n_pairs // 2
    for _ in range(blocks):
        if rng.random() < 0.5:
            seq.extend(["vm-first", "wam-first"])
        else:
            seq.extend(["wam-first", "vm-first"])
    if n_pairs % 2 == 1:
        seq.append("vm-first" if rng.random() < 0.5 else "wam-first")
    return seq


def write_input(rel_name: str, text: str) -> tuple[Path, Path]:
    host_path = INPUTS_DIR / rel_name
    host_path.parent.mkdir(parents=True, exist_ok=True)
    host_path.write_text(text, encoding="utf-8")
    cont_path = BENCH_CONT / "inputs" / rel_name
    return host_path, cont_path


def fib_exact(n: int) -> int:
    a, b = 0, 1
    for _ in range(n):
        a, b = b, a + b
    return a


def make_case(
    *,
    cid: str,
    group: str,
    category: str,
    host_path: Path,
    cont_path: Path,
    oracle_kind: str,
    expected: dict,
    cap_s: int,
    pairs: int,
    sched_rng: random.Random,
    generator_seed: str | int,
    auxiliary_inputs: list[dict] | None = None,
    notes: str = "",
) -> dict:
    return {
        "id": cid,
        "group": group,
        "category": category,
        "host_path": str(host_path),
        "container_path": str(cont_path),
        "sha256": sha256_file(host_path),
        "byte_len": host_path.stat().st_size,
        "auxiliary_inputs": auxiliary_inputs or [],
        "generator_seed": generator_seed,
        "oracle_kind": oracle_kind,
        "expected": expected,
        "cap_s": cap_s,
        "kill_grace_s": 5.0,
        "cpu_affinity": [0],
        "pairs": pairs,
        "order_schedule": balanced_schedule(sched_rng, pairs),
        "commands": {
            "vm": [str(BIN_CONT), str(cont_path)],
            "wam": [str(BIN_CONT), "--wam", str(cont_path)],
        },
        "notes": notes,
    }


def main() -> int:
    INPUTS_DIR.mkdir(parents=True, exist_ok=True)
    gen_rng = random.Random(MANIFEST_SEED)
    sched_rng = random.Random(SCHEDULE_SEED)

    cases: list[dict] = []

    def add_generated(
        cid: str,
        group: str,
        category: str,
        src: str,
        oracle_kind: str,
        expected: dict,
        cap_s: int = 10,
        pairs: int = MAIN_PAIRS,
        auxiliary_inputs: list[dict] | None = None,
        notes: str = "",
    ) -> None:
        hp, cp = write_input(f"{cid}.metta", src)
        cases.append(
            make_case(
                cid=cid,
                group=group,
                category=category,
                host_path=hp,
                cont_path=cp,
                oracle_kind=oracle_kind,
                expected=expected,
                cap_s=cap_s,
                pairs=pairs,
                sched_rng=sched_rng,
                generator_seed=MANIFEST_SEED,
                auxiliary_inputs=auxiliary_inputs,
                notes=notes,
            )
        )

    def add_golden(
        cid: str,
        group: str,
        rel_example: str,
        expected_lines: list[str],
        cap_s: int = 10,
        pairs: int = MAIN_PAIRS,
        category: str = "workload_golden",
        notes: str = "",
    ) -> None:
        hp = REPO_HOST / rel_example
        cp = REPO_CONT / rel_example
        cases.append(
            make_case(
                cid=cid,
                group=group,
                category=category,
                host_path=hp,
                cont_path=cp,
                oracle_kind="golden_test_true",
                expected={"lines": expected_lines},
                cap_s=cap_s,
                pairs=pairs,
                sched_rng=sched_rng,
                generator_seed="static_golden",
                notes=notes,
            )
        )

    # ── 1. Compute Workloads: fib, fibsmart, factorial ───────────────────────────
    for n, tag in [(15, "small"), (25, "medium"), (32, "near_limit"), (33, "wam_10s_cap")]:
        src = (
            "(= (fib $N) (if (< $N 2) $N (+ (fib (- $N 1)) (fib (- $N 2)))))\n"
            f"!(fib {n})\n"
        )
        add_generated(f"fib_{n}", "compute", "workload", src, "exact_scalar", {"values": [str(fib_exact(n))]}, notes=tag)
    add_golden("fib_30_golden", "compute", "examples/fib.metta", ["[true]"], notes="golden")
    add_generated(
        "fib_33_diag120",
        "compute",
        "diagnostic_120s",
        "(= (fib $N) (if (< $N 2) $N (+ (fib (- $N 1)) (fib (- $N 2)))))\n!(fib 33)\n",
        "exact_scalar",
        {"values": [str(fib_exact(33))]},
        cap_s=120,
        pairs=DIAG_PAIRS,
        notes="120s diagnostic cap for WAM 10s timeout",
    )

    add_golden("fibsmart_100_golden", "compute", "examples/fibsmart.metta", ["[true]"], notes="golden")
    for n, tag in [(10000, "small"), (50000, "medium"), (150000, "near_limit")]:
        src = (
            "(= (fib-tr $n $a $b) (if (== $n 0) $a (fib-tr (- $n 1) $b (+ $a $b))))\n"
            "(= (fib $n) (fib-tr $n 0 1))\n"
            f"!(fib {n})\n"
        )
        add_generated(f"fibsmart_{n}", "compute", "workload", src, "exact_scalar", {"values": [str(fib_exact(n))]}, notes=tag)

    add_golden("factorial_10_golden", "compute", "examples/factorial.metta", ["[true]"], notes="golden")
    for n, tag in [(4000, "small"), (25000, "medium"), (50000, "near_limit")]:
        src = "(= (facF $n) (if (== $n 0) 1 (* $n (facF (- $n 1)))))\n" f"!(facF {n})\n"
        add_generated(f"factorial_{n}", "compute", "workload", src, "exact_scalar", {"values": [str(math.factorial(n))]}, notes=tag)

    # ── 2. Space Queries: foldallmatch, foldallspacecount ────────────────────────
    add_golden("foldallmatch_golden", "space_queries", "examples/foldallmatch.metta", ["[true]", "[true]"], notes="golden")
    for k, tag in [(100, "small"), (1000, "medium"), (10000, "near_limit"), (30000, "wam_stack_boundary")]:
        modes = ["broad"] if k in (100, 30000) else ["zero", "selective", "broad"]
        for mode in modes:
            lines = [f"(kb {i} {i % 100})" for i in range(1, k + 1)]
            if mode == "broad":
                pat = "(kb $n $m)"
                exp = sum(i + 1 for i in range(1, k + 1))
                cnt = k
            elif mode == "selective":
                pat = "(kb $n 7)"
                exp = sum(i + 1 for i in range(1, k + 1) if (i % 100) == 7)
                cnt = sum(1 for i in range(1, k + 1) if (i % 100) == 7)
            else:
                pat = "(kb $n 999)"
                exp = 0
                cnt = 0
            lines.append(f"!(foldall + (match &self {pat} (+ $n 1)) 0)")
            add_generated(
                f"foldallmatch_{k}_{mode}",
                "space_queries",
                "workload",
                "\n".join(lines) + "\n",
                "exact_scalar",
                {"values": [str(exp)]},
                notes=f"{tag}; expected_matches={cnt}; fold_sum={exp}",
            )

    add_golden("foldallspacecount_golden", "space_queries", "examples/foldallspacecount.metta", ["[true]"], notes="golden")
    for k, tag in [(100, "small"), (1000, "medium"), (10000, "near_limit"), (30000, "wam_stack_boundary")]:
        modes = ["broad"] if k in (100, 30000) else ["zero", "selective", "broad"]
        for mode in modes:
            lines = [f"(foo {i} {i % 100})" for i in range(1, k + 1)]
            if mode == "broad":
                pat = "(foo $1 $2)"
                cnt = k
            elif mode == "selective":
                pat = "(foo $1 7)"
                cnt = sum(1 for i in range(1, k + 1) if (i % 100) == 7)
            else:
                pat = "(foo $1 999)"
                cnt = 0
            lines.extend([
                f"(= (countitem) (let $x (match &self {pat} (foo $1 $2)) 1))",
                "(= (merge $a $b) (+ $a $b))",
                "!(foldall merge (countitem) 0)",
            ])
            add_generated(
                f"foldallspacecount_{k}_{mode}",
                "space_queries",
                "workload",
                "\n".join(lines) + "\n",
                "exact_scalar",
                {"values": [str(cnt)]},
                notes=f"{tag}; expected_matches={cnt}",
            )

    # ── 3. Scaling: peano, permutations, scale ─────────────────────────────────
    def peano_src(k: int) -> str:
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

    for k, tag in [(20, "small"), (50, "medium"), (150, "near_limit"), (200, "wam_10s_cap")]:
        add_generated(f"peano_{k}", "scaling", "workload", peano_src(k), "exact_scalar", {"values": [str(k + 1)]}, notes=tag)
    add_golden("peano_300_golden", "scaling", "examples/peano.metta", ["[true]"], notes="golden")
    add_generated(
        "peano_300_diag120",
        "scaling",
        "diagnostic_120s",
        peano_src(300),
        "exact_scalar",
        {"values": ["301"]},
        cap_s=120,
        pairs=DIAG_PAIRS,
        notes="120s diagnostic cap for WAM 10s timeout",
    )

    def perm_src(m: int) -> str:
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
        return "\n".join(
            [" ".join(neqs)]
            + e_facts
            + [
                "!(length (collapse (match &self\n"
                f"                                (, {body}\n"
                f"                                   (E {vars_str} $x $state))\n"
                "                                (state1 $state))))"
            ]
        ) + "\n"

    for m, tag in [(4, "small"), (5, "medium_low"), (6, "medium"), (7, "near_limit_vm")]:
        add_generated(f"permutations_{m}", "scaling", "workload", perm_src(m), "exact_scalar", {"values": [str(math.factorial(m + 1))]}, notes=tag)
    add_golden("permutations_8_golden", "scaling", "examples/permutations.metta", ["[true]"], notes="golden")
    add_generated(
        "permutations_7_diag120",
        "scaling",
        "diagnostic_120s",
        perm_src(7),
        "exact_scalar",
        {"values": [str(math.factorial(8))]},
        cap_s=120,
        pairs=DIAG_PAIRS,
        notes="120s diagnostic cap for WAM 10s timeout",
    )
    add_generated(
        "permutations_8_diag120",
        "scaling",
        "diagnostic_120s",
        perm_src(8),
        "exact_scalar",
        {"values": [str(math.factorial(9))]},
        cap_s=120,
        pairs=DIAG_PAIRS,
        notes="120s diagnostic cap for golden M=8",
    )

    def scale_src(k: int) -> str:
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

    for k, tag in [(1000, "small"), (10000, "medium"), (50000, "medium_high"), (150000, "near_limit"), (200000, "wam_10s_cap")]:
        exp_str = f"(all: {k} first: 1 second: {k // 10} rel: 1 both: 1)"
        add_generated(f"scale_{k}", "scaling", "workload", scale_src(k), "exact_scalar", {"values": [exp_str]}, notes=tag)
    add_golden("scale_1000000_golden", "scaling", "examples/scale.metta", ["[true]"], notes="golden")
    add_generated(
        "scale_200000_diag120",
        "scaling",
        "diagnostic_120s",
        scale_src(200000),
        "exact_scalar",
        {"values": ["(all: 200000 first: 1 second: 20000 rel: 1 both: 1)"]},
        cap_s=120,
        pairs=DIAG_PAIRS,
        notes="120s diagnostic cap for WAM 10s timeout",
    )

    # ── 4. Correctness Edge Cases ──────────────────────────────────────────────
    add_generated("edge_empty_program", "correctness_edge", "edge", "; empty program\n", "exact_empty_program", {})
    add_generated("edge_empty_uncollapsed", "correctness_edge", "edge", "!(empty)\n", "exact_uncollapsed_empty", {})
    add_generated("edge_empty_collapsed", "correctness_edge", "edge", "!(collapse (empty))\n", "exact_list_ordered", {"queries": [[]]})
    add_generated("edge_singleton", "correctness_edge", "edge", "(item 42)\n!(collapse (match &self (item $x) $x))\n", "exact_list_ordered", {"queries": [["42"]]})
    add_generated(
        "edge_duplicate_eval_clauses",
        "correctness_edge",
        "edge",
        "(= (dup a) 7)\n(= (dup b) 7)\n(= (dup c) 8)\n!(collapse (dup $x))\n",
        "exact_multiset_unordered",
        {"queries": [["7", "7", "8"]]},
    )
    add_generated(
        "edge_duplicate_space_facts",
        "correctness_edge",
        "edge",
        "(d 1)\n(d 1)\n(d 2)\n!(collapse (match &self (d $x) $x))\n",
        "exact_multiset_unordered",
        {"queries": [["1", "2"]]},
        notes="MORK space is a PathMap set of unique atoms",
    )
    add_generated(
        "edge_no_match",
        "correctness_edge",
        "edge",
        "(item 1)\n!(collapse (match &self (item 999) $x))\n",
        "exact_list_ordered",
        {"queries": [[]]},
    )
    many_vals = [str(gen_rng.randint(1, 50)) for _ in range(200)]
    many_facts = "\n".join(f"(many {i} {v})" for i, v in enumerate(many_vals, start=1))
    add_generated(
        "edge_many_answer_200",
        "correctness_edge",
        "edge",
        f"{many_facts}\n!(collapse (match &self (many $i $v) $v))\n",
        "exact_multiset_unordered",
        {"queries": [many_vals]},
        notes="preserves duplicates across 200 distinct facts",
    )
    add_generated(
        "edge_ordered_superpose",
        "correctness_edge",
        "edge",
        "!(collapse (superpose (3 1 2 2 5)))\n",
        "exact_list_ordered",
        {"queries": [["3", "1", "2", "2", "5"]]},
        notes="preserves exact order and duplicates",
    )
    add_generated(
        "edge_once_first_answer",
        "correctness_edge",
        "edge",
        "(= (g) 10)\n(= (g) 20)\n!(once (g))\n",
        "exact_scalar",
        {"values": ["10"]},
    )
    add_generated(
        "edge_expected_parse_error",
        "correctness_edge",
        "edge",
        "!(+ 1 2\n",
        "expected_error",
        {"stderr_any_of": {"vm": ["unclosed '('"], "wam": ["unexpected end of input"]}},
    )
    add_generated(
        "edge_expected_missing_import",
        "correctness_edge",
        "edge",
        '!(import! &self "nonexistent_file_xyz.metta")\n',
        "expected_error",
        {"stderr_any_of": {"vm": ["import!: cannot find"], "wam": ["import!: cannot find"]}},
    )

    # ── 5. Ticket 65 Component Microbenchmarks (8 component rows) ────────────────
    # Row 1: CLI, parsing, symbols, types & initialization
    add_generated("comp_c1_startup_empty", "comp_1_cli_init", "component", "; noop\n", "exact_empty_program", {})
    facts_2000 = "\n".join(f"(sym_fact_{i % 50} {i})" for i in range(2000))
    add_generated("comp_c1_parse_2000_facts", "comp_1_cli_init", "component", f"{facts_2000}\n!(+ 0 0)\n", "exact_scalar", {"values": ["0"]})
    queries_100 = "\n".join(f"!(+ {i} 1)" for i in range(100))
    add_generated("comp_c1_repeated_100q", "comp_1_cli_init", "component", queries_100 + "\n", "exact_scalar_lines", {"values": [str(i + 1) for i in range(100)]})

    # Row 2: Compilation & installation
    rules_50_a4 = "\n".join(f"(= (rf50_{i} $a $b $c $d) (+ $a (+ $b (+ $c (+ $d {i})))))" for i in range(50))
    add_generated("comp_c2_compile_50_a4", "comp_2_compile_install", "component", f"{rules_50_a4}\n!(rf50_49 1 2 3 4)\n", "exact_scalar", {"values": ["59"]})
    rules_400_a4 = "\n".join(f"(= (rf400_{i} $a $b $c $d) (+ $a (+ $b (+ $c (+ $d {i})))))" for i in range(400))
    add_generated("comp_c2_compile_400_a4", "comp_2_compile_install", "component", f"{rules_400_a4}\n!(rf400_399 1 2 3 4)\n", "exact_scalar", {"values": ["409"]})
    rules_400_a1 = "\n".join(f"(= (ru400_{i} $a) (+ $a {i}))" for i in range(400))
    add_generated("comp_c2_compile_400_a1", "comp_2_compile_install", "component", f"{rules_400_a1}\n!(ru400_399 1)\n", "exact_scalar", {"values": ["400"]})

    # Row 3: Dispatch, builtins & control flow
    add_generated(
        "comp_c3_direct_loop_5000",
        "comp_3_dispatch_builtins",
        "component",
        "(= (countdown $n $acc) (if (== $n 0) $acc (countdown (- $n 1) (+ $acc 1))))\n!(countdown 5000 0)\n",
        "exact_scalar",
        {"values": ["5000"]},
    )
    list_200 = " ".join(str(i) for i in range(1, 201))
    exp_200 = [str(i + 1) for i in range(1, 201)]
    add_generated(
        "comp_c3_higher_order_map_200",
        "comp_3_dispatch_builtins",
        "component",
        f"(= (inc $x) (+ $x 1))\n!(map-atom ({list_200}) inc)\n",
        "exact_list_ordered",
        {"queries": [exp_200]},
    )

    # Row 4: Matching, unification & search
    deep20 = "z"
    for _ in range(20):
        deep20 = f"(s {deep20})"
    add_generated(
        "comp_c4_deep_unify_20",
        "comp_4_match_search",
        "component",
        f"(= (peel (s (s (s (s (s $x)))))) $x)\n!(peel {deep20})\n",
        "exact_scalar",
        {"values": ["(s (s (s (s (s (s (s (s (s (s (s (s (s (s (s z)))))))))))))))"]},
    )
    add_generated(
        "comp_c4_branch_search_all",
        "comp_4_match_search",
        "component",
        "(= (bit) 0)\n(= (bit) 1)\n!(collapse (let* (($a (bit)) ($b (bit)) ($c (bit)) ($d (bit))) ($a $b $c $d)))\n",
        "exact_multiset_unordered",
        {"queries": [[f"({a} {b} {c} {d})" for a in (0, 1) for b in (0, 1) for c in (0, 1) for d in (0, 1)]]},
    )
    add_generated(
        "comp_c4_branch_search_once",
        "comp_4_match_search",
        "component",
        "(= (bit) 0)\n(= (bit) 1)\n!(once (let* (($a (bit)) ($b (bit)) ($c (bit)) ($d (bit))) ($a $b $c $d)))\n",
        "exact_scalar",
        {"values": ["(0 0 0 0)"]},
    )

    # Row 5: MORK space & state
    add_generated(
        "comp_c5_space_mutate_1000",
        "comp_5_mork_space",
        "component",
        "(= (ins $k) (if (== $k 0) done (let $t (add-atom &self (node $k)) (ins (- $k 1)))))\n"
        "(= (del $k) (if (== $k 0) done (let $t (remove-atom &self (node $k)) (del (- $k 1)))))\n"
        "!(let* (($a (ins 1000)) ($b (del 500))) (length (collapse (match &self (node $x) $x))))\n",
        "exact_scalar",
        {"values": ["500"]},
    )
    space_5k = "\n".join(f"(row {i} {i % 50})" for i in range(1, 5001))
    add_generated(
        "comp_c5_space_exact_5000",
        "comp_5_mork_space",
        "component",
        f"{space_5k}\n!(collapse (match &self (row 2500 $v) $v))\n",
        "exact_list_ordered",
        {"queries": [["0"]]},
    )

    # Row 6: Representation & memory
    add_generated(
        "comp_c6_repr_build_1000",
        "comp_6_repr_memory",
        "component",
        "(= (mk $n $acc) (if (== $n 0) $acc (mk (- $n 1) (s $acc))))\n"
        "(= (depth $x) (if (== $x z) 0 (let (s $p) $x (+ 1 (depth $p)))))\n"
        "!(depth (mk 1000 z))\n",
        "exact_scalar",
        {"values": ["1000"]},
    )

    # Row 7: Answer handling & output
    ans_1000 = "\n".join(f"(ans {i})" for i in range(1, 1001))
    add_generated(
        "comp_c7_answer_1000",
        "comp_7_answer_output",
        "component",
        f"{ans_1000}\n!(collapse (match &self (ans $x) $x))\n",
        "exact_multiset_unordered",
        {"queries": [[str(i) for i in range(1, 1001)]]},
    )

    # Row 8: Imports, bridges & optional paths
    helper_hp, helper_cp = write_input("helper_lib.metta", "(= (helper-double $x) (* $x 2))\n")
    add_generated(
        "comp_c8_import_metta",
        "comp_8_bridges_optional",
        "component",
        f'!(import! &self "{helper_cp}")\n!(helper-double 21)\n',
        "exact_scalar_by_backend",
        {"vm": ["42"], "wam": ["True", "42"]},
        auxiliary_inputs=[
            {
                "role": "import_helper",
                "host_path": str(helper_hp),
                "container_path": str(helper_cp),
                "sha256": sha256_file(helper_hp),
                "byte_len": helper_hp.stat().st_size,
            }
        ],
        notes="VM top-level import! returns None (1 output line); WAM prints [True] (2 output lines)",
    )
    add_generated(
        "comp_c8_py_minimal",
        "comp_8_bridges_optional",
        "component",
        "(= (imp $n) (py-call (importlib.import_module $n)))\n"
        "(= (ga $o $a) (py-call (getattr $o $a)))\n"
        "(= (ap1 $f $x) (py-call ($f $x)))\n"
        "!(ap1 (ga (imp math) sqrt) 16)\n",
        "exact_scalar",
        {"values": ["4"]},
    )
    add_golden("comp_c8_py_torch_golden", "comp_8_bridges_optional", "examples/torch.metta", ["[true]"], category="component", notes="data-carrying torch matmul")
    add_golden("comp_c8_prolog_tp_golden", "comp_8_bridges_optional", "examples/translatepredicate.metta", ["[true]"], category="component", notes="minimal translatePredicate")
    list_a = " ".join(str(i) for i in range(1, 51))
    list_b = " ".join(str(i) for i in range(51, 101))
    list_ab = " ".join(str(i) for i in range(1, 101))
    add_generated(
        "comp_c8_prolog_append_100",
        "comp_8_bridges_optional",
        "component",
        f"!(progn (translatePredicate (append ({list_a}) ({list_b}) $z)) $z)\n",
        "exact_scalar",
        {"values": [f"({list_ab})"]},
        notes="data-carrying translatePredicate append of 100 elements",
    )

    manifest = {
        "protocol_version": "64-v2",
        "manifest_seed": MANIFEST_SEED,
        "schedule_seed": SCHEDULE_SEED,
        "main_pairs": MAIN_PAIRS,
        "diag_pairs": DIAG_PAIRS,
        "warmup_policy": "per_case",
        "per_case_warmup_pairs": 1,
        "cpu_affinity": [0],
        "kill_grace_s": 5.0,
        "practical_diff_threshold_pct": 5.0,
        "pins": {
            "app_repo": str(REPO_HOST),
            "app_rev": "eec065fe5f473517fd6dd8c9466b2ebdcd11fac1",
            "wam_core_rev": "82d2901fbfd72a4cdb905237edfa822bfff82127",
            "mork_rev": "47694d1adf9ae5d7afc87a533b35b6f8f126e7b9",
            "pathmap_rev": "4f16b177d0c467983bf0df4f0b115d8d31ffbf66",
            "container_digest": IMAGE_DIGEST,
            "container_image_id": IMAGE_ID,
            "release_binary_host": str(BIN_HOST),
            "release_binary_container": str(BIN_CONT),
            "release_binary_sha256": sha256_file(BIN_HOST),
            "features_enabled": ["wam", "python-bridge", "prolog-bridge"],
            "features_disabled_uncompilable": ["plugins"],
            "features_disabled_instrumentation": ["profile"],
            "rustc": "rustc 1.98.0 (88d9e12ae 2026-08-18)",
            "cargo": "cargo 1.98.0 (797e8a9bc 2026-08-05)",
            "rustflags": "-C target-cpu=native",
            "rustc_bootstrap": "1",
            "cpu_affinity": [0],
            "kill_grace_s": 5.0,
            "thread_policy": "inherit_cpu_affinity_default_pools",
        },
        "cases": cases,
    }

    out_path = BENCH_DIR / "manifest.json"
    out_path.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    print(f"Wrote {out_path} with {len(cases)} cases")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
