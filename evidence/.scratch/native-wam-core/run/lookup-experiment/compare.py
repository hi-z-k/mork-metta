import os
from pathlib import Path
import random
import statistics
import subprocess
import sys
import tempfile

root = Path("/tmp/mork-ticket10.kh0bJH")
executables = {
    "base": Path(sys.argv[1]).resolve(),
    "candidate": Path(sys.argv[2]).resolve(),
}
cpu = min(os.sched_getaffinity(0))
os.sched_setaffinity(0, {cpu})
rng = random.Random(17)
query = "!(collapse (match &self (jn $x) (match &self (jrnone $x) $x)))"
for count, hits in [(0, 0), (1000, 0), (20000, 0), (20000, 1), (20000, 1000)]:
    path = root / f"{count}-{hits}.metta"
    path.write_text("(jrnone nomatch)\n" + "".join(f"(jn {i})\n" for i in range(1, count + 1))
                    + "".join(f"(jrnone {i})\n" for i in range(1, hits + 1)))
    rows = dict(base=[], candidate=[])
    for block in range(9):
        order = list(rows)
        if block % 2:
            order.reverse()
        answers = []
        for role in order:
            with tempfile.TemporaryFile() as stdout, tempfile.TemporaryFile() as stderr:
                command = [str(executables[role]), str(path), query, str(2 if count == 20000 else 10)]
                with subprocess.Popen(command, stdout=stdout, stderr=stderr) as child:
                    _, status, usage = os.wait4(child.pid, 0)
                    child.returncode = os.waitstatus_to_exitcode(status)
                stderr.seek(0)
                timing = stderr.read()
                if child.returncode:
                    raise subprocess.CalledProcessError(child.returncode, command, stderr=timing)
                init, load, first, repeats, iterations = map(int, timing.split())
                rss = usage.ru_maxrss
                stdout.seek(0)
                answers.append(stdout.read())
            if block:
                rows[role].append((load / 1e6, repeats / iterations / 1e6, rss))
        if answers[0] != answers[1]:
            raise RuntimeError(f"different answers: {count} facts, {hits} hits, block {block}")
    pairs = list(zip(rows["candidate"], rows["base"]))
    bootstrap = []
    for _ in range(10000):
        sample = rng.choices(pairs, k=len(pairs))
        bootstrap.append(statistics.median(c[1] for c, _ in sample)
                         / statistics.median(b[1] for _, b in sample))
    bootstrap.sort()
    base, candidate = ([statistics.median(column) for column in zip(*rows[role])]
                       for role in rows)
    print(f"{count=} {hits=} [load ms, repeat ms, peak RSS KiB] "
          f"{base=} {candidate=} ratio={candidate[1]/base[1]:.3f} "
          f"95% CI [{bootstrap[250]:.3f}, {bootstrap[9749]:.3f}]", flush=True)
