from pathlib import Path
from statistics import median
from tempfile import TemporaryDirectory, TemporaryFile
from time import perf_counter
import os
import sys

binary = Path(sys.argv[1]).resolve()
root = Path(sys.argv[2]).resolve()
env = {**os.environ, "RAYON_NUM_THREADS": "4"}

def measure(file, extra):
    with TemporaryFile() as out, TemporaryFile() as err:
        actions = [(os.POSIX_SPAWN_DUP2, out.fileno(), 1),
                   (os.POSIX_SPAWN_DUP2, err.fileno(), 2)]
        argv = ["timeout", "-k", "2", "30", str(binary), *extra, str(file)]
        start = perf_counter()
        pid = os.posix_spawnp(argv[0], argv, env, file_actions=actions)
        _, status, usage = os.wait4(pid, 0)
        elapsed = perf_counter() - start
        out.seek(0)
        err.seek(0)
        return elapsed, usage.ru_maxrss, os.waitstatus_to_exitcode(status), out.read(), err.read()

def normalize(stdout, wam):
    lines = [line.strip() for line in stdout.decode().splitlines() if line.strip()]
    return [line[1:-1] for line in lines if line != "[]"] if wam else lines

with TemporaryDirectory() as temporary:
    startup = Path(temporary) / "startup.metta"
    startup.write_text("")
    lookup = Path(temporary) / "match-2048.metta"
    lookup.write_text("".join(f"(fact {i})\n" for i in range(2048))
                      + "!(size-atom (collapse (match &self (fact $n) $n)))\n")
    inputs = [startup, *(root / "examples" / (name + ".metta") for name in
              ("factorial", "fibsmart", "matchnested2")), lookup]
    print("workload\tvm sec\tvm peak KiB\twam sec\twam peak KiB\tresult")
    for file in inputs:
        results = {"vm": [], "wam": []}
        # One warm-up per backend, then alternate order for six measured pairs.
        for extra in ([], ["--wam"]):
            measure(file, extra)
        for run in range(6):
            order = ("vm", "wam") if run % 2 == 0 else ("wam", "vm")
            for backend in order:
                results[backend].append(measure(file, ["--wam"] if backend == "wam" else []))
        vm, wam = results["vm"], results["wam"]
        failures = sorted({item[2] for item in vm + wam if item[2]})
        comparison = "exit " + repr(failures) if failures else (
            "same" if all(normalize(a[3], False) == normalize(b[3], True)
                          for a, b in zip(vm, wam)) else "different")
        stats = [f"{median(s[0] for s in backend):.4f}\t{max(s[1] for s in backend)}"
                 for backend in (vm, wam)]
        print(file.stem, *stats, comparison, sep="\t", flush=True)
