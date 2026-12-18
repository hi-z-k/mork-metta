"""Compare matching read-only operations on reused machines, using wam_warm.rs."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import random
from statistics import median
import subprocess

from wam_compare import (
    ROLES, SEED, block_orders, bootstrap_ratio, case_sources, semantic_output, sha256_file,
)


def cases():
    sources = case_sources()
    for name, count in (("query_hit", 100), ("query_miss", 100), ("recursion_search", 100),
                        ("broad_match_20000", 3), ("join_none_20000", 2)):
        defs, query = sources[name].rstrip().rsplit("\n", 1)
        yield name, defs + "\n", query, count
    yield "arithmetic", "", "!(+ (* 7 6) (- 9 8))", 1000
    yield "increment", "(= (inc $x) (+ $x 1))\n", "!(inc 7)", 10000


def measure(binary, role, path, query, count, case):
    result = subprocess.run([binary, path, query, str(count)], capture_output=True,
                            check=True, timeout=120)
    init, load, first, total, completed = map(int, result.stderr.split())
    if completed != count:
        raise ValueError("incomplete query loop")
    answers = semantic_output(case, role, result.stdout)
    return dict(init_ns=init, load_ns=load, first_ns=first, repeat_ns=total / count,
                iterations=count, answers=answers, sha256=hashlib.sha256(result.stdout).hexdigest())


def ratio_for(data, left, right):
    a, b = data[left], data[right]
    reference = b[0]["answers"]
    if any(row["answers"] != reference for row in a + b):
        return "different answers"
    ratio, ci = bootstrap_ratio([r["repeat_ns"] for r in a], [r["repeat_ns"] for r in b])
    return f"{ratio:.3f}" + (f" [{ci[0]:.3f}, {ci[1]:.3f}]" if ci else "")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for role in ROLES:
        parser.add_argument("--" + role, required=True, type=Path)
    parser.add_argument("--out", required=True, type=Path)
    parser.add_argument("--blocks", type=int, default=12)
    args = parser.parse_args()
    if args.blocks < 1:
        parser.error("expected at least one block")
    binaries = {role: getattr(args, role).resolve() for role in ROLES}
    cpu = min(os.sched_getaffinity(0))
    os.sched_setaffinity(0, {cpu})
    out = args.out
    out.mkdir(parents=True)
    manifest = dict(cpu=cpu, blocks=args.blocks, seed=SEED,
                    binaries={k: [str(v), sha256_file(v)] for k, v in binaries.items()})
    (out / "provenance.json").write_text(json.dumps(manifest, indent=2))
    rng = random.Random(SEED)
    comparisons = [
        "", "| Case | Baseline / VM | Candidate / baseline | Candidate / VM |",
        "|---|---:|---:|---:|",
    ]
    report = ["# Reused machines", "",
              "Times are medians in microseconds. Loading includes definition parsing. "
              "First and repeated calls include answer formatting. Repeated calls check every answer.",
              "Each process constructs one machine and runs a single read-only query repeatedly.",
              "Ratios compare repeated calls. Brackets give paired block-bootstrap 95% intervals.",
              "Values above one mean that the numerator took longer.", "",
              "| Case | Engine | Init | Load | First | Repeated |",
              "|---|---|---:|---:|---:|---:|"]
    with (out / "samples.jsonl").open("w") as stream:
        for name, defs, query, count in cases():
            path = out / (name + ".metta")
            path.write_text(defs)
            data = {role: [] for role in ROLES}
            for block, order in enumerate(block_orders(args.blocks, rng), 1):
                for role in order:
                    row = measure(binaries[role], role, path, query, count, name)
                    row.update(case=name, block=block, role=role, query=query, order=order,
                               load_avg=os.getloadavg())
                    print(json.dumps(row), file=stream, flush=True)
                    data[role].append(row)
            for role, rows in data.items():
                values = [median(r[field] for r in rows) / 1000
                          for field in ("init_ns", "load_ns", "first_ns", "repeat_ns")]
                times = " | ".join(f"{v:.3f}" for v in values)
                report.append(f"| {name} | {role} | {times} |")
            ratios = [ratio_for(data, left, right) for left, right in (
                ("base", "vm"), ("candidate", "base"), ("candidate", "vm"),
            )]
            comparisons.append(f"| {name} | {' | '.join(ratios)} |")
            (out / "report.md").write_text("\n".join(report + comparisons) + "\n")


if __name__ == "__main__":
    main()
