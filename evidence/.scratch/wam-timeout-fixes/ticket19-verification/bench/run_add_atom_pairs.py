import csv
import hashlib
import json
import os
import subprocess
import time
from pathlib import Path

verif = Path("/verif")
bench_dir = verif / "bench"
raw_dir = bench_dir / "raw"
baseline_bin = verif / "bin/baseline-mork-metta"
candidate_bin = verif / "bin/candidate-mork-metta"
fixture = bench_dir / "add_atom_bench.metta"


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def run_once(exe: Path, tag: str) -> dict:
    so_p = raw_dir / f"{tag}.stdout"
    se_p = raw_dir / f"{tag}.stderr"
    argv = ["timeout", "30", str(exe), "--wam", str(fixture)]
    t0 = time.monotonic()
    with so_p.open("wb") as so, se_p.open("wb") as se:
        with subprocess.Popen(argv, cwd=verif, stdout=so, stderr=se) as proc:
            _, status, usage = os.wait4(proc.pid, 0)
            rc = os.waitstatus_to_exitcode(status)
    wall = time.monotonic() - t0
    so_b = so_p.read_bytes()
    se_b = se_p.read_bytes()
    return {
        "tag": tag,
        "exit_code": rc,
        "wall_s": round(wall, 6),
        "cpu_s": round(usage.ru_utime + usage.ru_stime, 6),
        "rss_kib": usage.ru_maxrss,
        "stdout": so_b.decode("utf-8", errors="replace"),
        "stderr": se_b.decode("utf-8", errors="replace"),
        "stdout_sha256": sha256_bytes(so_b),
    }


rows = []
for pair in (1, 2, 3):
    order = (
        (("baseline", baseline_bin), ("candidate", candidate_bin))
        if pair % 2 == 1
        else (("candidate", candidate_bin), ("baseline", baseline_bin))
    )
    for role, exe in order:
        r = run_once(exe, f"add-atom-20k-p{pair}-{role}")
        r["pair"] = pair
        r["role"] = role
        rows.append(r)
        print(
            f"add-atom-20k\tp{pair}\t{role}\texit={r['exit_code']}\twall={r['wall_s']:.3f}s\tcpu={r['cpu_s']:.3f}s\trss={r['rss_kib']}KiB\tstdout={r['stdout'].strip().replace(chr(10), ' | ')}"
        )

(bench_dir / "add_atom_results.json").write_text(json.dumps(rows, indent=2))
