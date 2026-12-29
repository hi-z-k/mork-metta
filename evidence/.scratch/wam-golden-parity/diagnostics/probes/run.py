from __future__ import annotations

import argparse
import csv
import hashlib
from math import factorial
import os
from pathlib import Path
import re
import subprocess
import time

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[3].parent / "mork-metta-wam-integration"
BINARY = HERE.parent / "baseline-bin"
EXAMPLES = ROOT / "examples"
CASES = {}


def add(name, source, expected=None, backends=("vm", "wam")):
    CASES[name] = (source, expected, backends)


def forms(name):
    source = (EXAMPLES / f"{name}.metta").read_text()
    definitions = []
    assertions = []
    previous_end = 0
    for match in re.finditer(r"(?m)^!\(test ", source):
        start = match.start()
        definitions.append(source[previous_end:start])
        depth = 0
        in_comment = False
        for pos in range(start + 1, len(source)):
            char = source[pos]
            if in_comment:
                in_comment = char != "\n"
            elif char == ";":
                in_comment = True
            elif char == "(":
                depth += 1
            elif char == ")":
                depth -= 1
                if depth == 0:
                    previous_end = pos + 1
                    assertions.append(source[start:previous_end] + "\n")
                    break
        else:
            raise ValueError(f"Unbalanced assertion in {name}")
    definitions.append(source[previous_end:])
    return "".join(definitions), assertions


for name in ("matespace_small", "matespace", "matespace2", "matespacefast",
             "peano", "permutations", "scale", "holbenchmark", "hyperpose_primes", "python", "torch"):
    golden = ROOT / "tests" / "golden" / f"{name}.expected"
    expected = "|".join(line[1:-1] for line in golden.read_text().splitlines() if line.startswith("["))
    add(f"full-{name}", EXAMPLES / f"{name}.metta", expected)

for name, sizes in {"matespace_small": (1, 2, 3), "matespace": (1, 3, 10),
                    "matespace2": (1, 3, 6), "matespacefast": (1, 6, 12)}.items():
    prefix, _ = forms(name)
    for size in sizes:
        add(f"{name}-count-{size}", prefix + f"!(length (collapse (mate-space-demo {size})))\n")
    if name == "matespace_small":
        for size in (1, 2):
            add(f"{name}-bindings-{size}", prefix + f"!(collapse (mate-space-demo {size}))\n")
        add("matespace-small-stages", prefix + """!(add-atom &self (num Z))
!(collapse (match &self (num $t) $t))
!(collapse (expand))
!(collapse (match &self (num $t) $t))
!(collapse (mate))
!(collapse (match &self (num $t) $t))
""")
        add("matespace-add-sequence", prefix + "".join(
            f"!(add-atom &self (num {term}))\n!(collapse (match &self (num $t) $t))\n"
            for term in ("Z", "(M Z)", "(W Z)", "(C Z)")
        ))
        for phase in ("expand", "mate"):
            seeds = "!(add-atom &self (num Z))\n" if phase == "expand" else """!(add-atom &self (num Z))
!(add-atom &self (num (M Z)))
!(add-atom &self (num (W Z)))
"""
            add(f"matespace-isolated-{phase}", prefix + seeds + f"!(collapse ({phase}))\n"
                + "!(collapse (match &self (num $t) $t))\n")

prefix, cases = forms("permutations")
body = cases[0].removeprefix("!(test (length (collapse ").rsplit("362880)", 1)[0].strip()
match = body[:-2]
add("permutations-first", prefix + f"!(once {match})\n")
add("permutations-all", prefix + f"!(length (collapse {match}))\n", "362880")
for size in (3, 5, 7):
    unequal = " ".join(f"({a} != {b})" for a in range(1, size + 1)
                       for b in range(1, size + 1) if a != b)
    variables = [f"$_{i}" for i in range(1, size + 1)]
    args = " ".join(variables)
    states = []
    for position in range(size + 1):
        slots = " ".join(variables[:position] + ["___"] + variables[position:])
        states.append(f"(E {args} {position + 1} ({slots}))")
    joins = " ".join(f"({variables[j]} != {variables[i]})"
                     for j in range(1, size) for i in range(j - 1, -1, -1))
    data = "\n".join([unequal, *states]) + "\n"
    pattern = f"(match &self (, {joins} (E {args} $x $state)) (state1 $state))"
    add(f"permutations-{size}-first", data + f"!(once {pattern})\n")
    add(f"permutations-{size}-all", data + f"!(length (collapse {pattern}))\n", str(factorial(size + 1)))


prefix, _ = forms("scale")
for size in (1000, 10000, 100000):
    setup = prefix + f"!(addK {size})\n"
    add(f"scale-{size}-load", setup, "done")
    for phase, spec, expected in (("all", "(q-all)", size), ("first", "(q-first 7)", 1),
                                   ("second", "(q-second 3)", size // 10),
                                   ("rel", "(q-rel r)", 1), ("both", "(q-both 42 2)", 1)):
        add(f"scale-{size}-{phase}", setup + f"!(test (length {spec}) {expected})\n", "done|true")

prefix, cases = forms("holbenchmark")
for phase, assertion, big, small, expected in zip(
    ("map", "fold", "apply", "poly"), cases, (1000000, 20000, 100000, 1000000),
    (10000, 200, 10000, 10000), (10000, 255000, 10000, 50015000), strict=True
):
    add(f"holbenchmark-{phase}-full", prefix + assertion, "true")
    small_assertion = assertion.replace(str(big), str(small), 1)
    small_assertion = re.sub(r"\d+\)\s*$", f"{expected})\n", small_assertion)
    add(f"holbenchmark-{phase}-small", prefix + small_assertion, "true")

prefix, cases = forms("hyperpose_primes")
add("hyperpose-variable", prefix + cases[0], "true")
add("hyperpose-reduced-all", prefix + """!(test (collapse (hyperpose ((prime? 101) (prime? 103) (prime? 107) (prime? 109)))) (True True True True))
""", "true")
add("hyperpose-reduced-once", prefix + """!(test (once (hyperpose ((prime? 535372570000000063) (prime? 101)))) True)
""", "true")
add("hyperpose-expensive-control", prefix + """!(test (prime? 535372570000000063) True)
""", "true")
add("hyperpose-cheap-control", prefix + """!(test (prime? 101) True)
""", "true")
for size in (50, 100, 125, 150, 200):
    prefix, _ = forms("peano")
    add(f"peano-{size}", prefix + f"!(test (length (collapse (demo-peano {size}))) {size + 1})\n", "true")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("group", choices=("baseline", "matespace", "compute", "space", "peano"))
    parser.add_argument("--binary", type=Path, default=BINARY)
    parser.add_argument("--backend", choices=("vm", "wam"))
    parser.add_argument("--output", type=Path)
    parser.add_argument("--filter", default=".*")
    args = parser.parse_args()
    groups = {
        "baseline": ("full-",),
        "matespace": ("matespace",),
        "compute": ("scale-", "holbenchmark-", "hyperpose-"),
        "space": ("permutations-",),
        "peano": ("peano-",),
    }
    out = args.output or HERE / args.group
    out.mkdir(exist_ok=True)
    binary_hash = hashlib.file_digest(args.binary.open("rb"), "sha256").hexdigest()
    with (out / "results.tsv").open("w") as table:
        writer = csv.writer(table, delimiter="\t")
        writer.writerow(("case", "backend", "exit", "seconds", "peak_rss_kib", "check", "stdout", "sha256"))
        for name, (source, expected, backends) in CASES.items():
            if not name.startswith(groups[args.group]) or not re.search(args.filter, name):
                continue
            if isinstance(source, Path):
                fixture = source
            else:
                fixture = out / f"{name}.metta"
                fixture.write_text(source)
            for backend in backends:
                if args.backend and backend != args.backend:
                    continue
                base = out / f"{name}-{backend}"
                raw = base.with_suffix(".stdout")
                err = base.with_suffix(".stderr")
                flag = ["--wam"] if backend == "wam" else []
                command = ["timeout", "--kill-after=1s", "10s", str(args.binary), *flag, str(fixture)]
                with raw.open("w") as stdout, err.open("w") as stderr:
                    start = time.monotonic()
                    with subprocess.Popen(command, cwd=EXAMPLES, stdout=stdout, stderr=stderr,
                                          env=os.environ | {"RAYON_NUM_THREADS": "4"}) as run:
                        _, status, usage = os.wait4(run.pid, 0)
                        run.returncode = os.waitstatus_to_exitcode(status)
                    timing = (f"{time.monotonic() - start:.3f}", usage.ru_maxrss)
                lines = raw.read_text().splitlines()
                actual = "|".join(line.removeprefix("[").removesuffix("]") for line in lines)
                if run.returncode == 124:
                    check = "TIMEOUT"
                elif run.returncode:
                    check = "ERROR"
                elif expected is None:
                    check = "OBSERVED"
                else:
                    check = "PASS" if actual == expected else "FAIL"
                writer.writerow((name, backend, run.returncode, *timing, check, actual[:400], binary_hash))
                table.flush()
                print(f"{name}/{backend}: {check} {timing[0]} s", flush=True)


if __name__ == "__main__":
    main()
