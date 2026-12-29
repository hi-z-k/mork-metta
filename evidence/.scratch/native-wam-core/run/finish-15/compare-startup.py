import csv
import io
import os
from pathlib import Path
from random import Random
from statistics import median
import subprocess
import sys
from time import perf_counter_ns

run = Path(__file__).resolve().parent
baseline = run.parent / "startup-15" / "candidate-cli"
candidate = Path(sys.argv[1]).resolve()
phase_bins = [run / "phases-baseline", run / "phases-candidate"]
cpu = min(os.sched_getaffinity(0))
os.sched_setaffinity(0, {cpu})
programs = {
    "empty": (run / "empty.metta", b""),
    "arithmetic": (run / "arithmetic.metta", b"[3]\n"),
}
blocks = int(sys.argv[2]) if len(sys.argv) > 2 else 16

with (run / "cold.csv").open("w") as cold, (run / "phases.csv").open("w") as phases:
    cold_writer = csv.writer(cold)
    cold_writer.writerow(["block", "engine", "case", "wall_us"])
    phase_writer = csv.writer(phases)
    phase_writer.writerow(["block", "engine", "core_us", "lists_us", "prelude_us", "app_us"])
    for block in range(blocks + 1):
        order = (0, 1) if block % 2 == 0 else (1, 0)
        for role in order:
            name = ("baseline", "candidate")[role]
            for case, (source, expected) in programs.items():
                start = perf_counter_ns()
                result = subprocess.run(
                    [[baseline, candidate][role], "--wam", "--all-answers", source],
                    capture_output=True,
                    check=True,
                    timeout=15,
                )
                elapsed_us = (perf_counter_ns() - start) / 1000
                if result.stdout != expected or result.stderr:
                    raise ValueError((case, result.stdout, result.stderr))
                cold_writer.writerow([block, name, case, elapsed_us])
            result = subprocess.run(
                [phase_bins[role]],
                capture_output=True,
                check=True,
                timeout=15,
                text=True,
            )
            [phases_sample] = list(csv.DictReader(io.StringIO(result.stdout)))
            phase_writer.writerow([block, name, *phases_sample.values()])

print(f"{blocks} paired blocks on CPU {cpu}, excluding one warmup block.")
print("| Measurement | Baseline (ms) | Candidate (ms) | Median paired change [95% interval] |")
print("|---|---:|---:|---:|")
for fname, case, key in [
    ("cold.csv", "empty", "wall_us"),
    ("cold.csv", "arithmetic", "wall_us"),
    ("phases.csv", None, "core_us"),
    ("phases.csv", None, "lists_us"),
    ("phases.csv", None, "prelude_us"),
    ("phases.csv", None, "app_us"),
]:
    with (run / fname).open() as samples:
        rows = [row for row in csv.DictReader(samples) if row["block"] != "0" and (
            case is None or row["case"] == case
        )]
    base = [float(row[key]) / 1000 for row in rows if row["engine"] == "baseline"]
    changed = [float(row[key]) / 1000 for row in rows if row["engine"] == "candidate"]
    ratios = [after / before - 1 for before, after in zip(base, changed, strict=True)]
    random = Random(15)
    distribution = sorted(median(random.choices(ratios, k=blocks)) for _ in range(4000))
    interval = f"[{distribution[100]:+.1%}, {distribution[3899]:+.1%}]"
    print(f"| {case or key} | {median(base):.3f} | {median(changed):.3f} | {median(ratios):+.1%} {interval} |")
