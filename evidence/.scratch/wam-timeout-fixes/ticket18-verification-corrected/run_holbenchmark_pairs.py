#!/usr/bin/env python3
"""Independent Ticket 18 verification runner for unchanged examples/holbenchmark.metta."""

import argparse
import csv
import hashlib
import json
import os
import platform
import subprocess
import time
from pathlib import Path


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def run_once(exe: Path, fixture: Path, cwd: Path, cap_s: int, raw_dir: Path, tag: str) -> dict:
    stdout_path = raw_dir / f"{tag}.stdout"
    stderr_path = raw_dir / f"{tag}.stderr"
    argv = ["timeout", str(cap_s), str(exe), "--wam", str(fixture)]
    t0 = time.monotonic()
    with stdout_path.open("wb") as so, stderr_path.open("wb") as se:
        with subprocess.Popen(argv, cwd=cwd, stdout=so, stderr=se) as proc:
            _, status, usage = os.wait4(proc.pid, 0)
            exit_code = os.waitstatus_to_exitcode(status)
            proc.returncode = exit_code
    wall_s = time.monotonic() - t0
    stdout_bytes = stdout_path.read_bytes()
    stderr_bytes = stderr_path.read_bytes()
    stdout_text = stdout_bytes.decode("utf-8", errors="replace")
    stderr_text = stderr_bytes.decode("utf-8", errors="replace")
    return {
        "tag": tag,
        "argv": argv,
        "exe": str(exe),
        "exe_sha256": sha256_file(exe),
        "exit_code": exit_code,
        "timed_out": exit_code == 124,
        "wall_s": round(wall_s, 6),
        "user_s": round(usage.ru_utime, 6),
        "sys_s": round(usage.ru_stime, 6),
        "cpu_s": round(usage.ru_utime + usage.ru_stime, 6),
        "rss_kib": usage.ru_maxrss,
        "stdout": stdout_text,
        "stderr": stderr_text,
        "stdout_lines": stdout_text.splitlines(),
        "stdout_sha256": sha256_bytes(stdout_bytes),
        "stderr_sha256": sha256_bytes(stderr_bytes),
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--verif-dir", type=Path, required=True)
    parser.add_argument("--active-dir", type=Path, required=True)
    args = parser.parse_args()

    verif = args.verif_dir.resolve()
    active = args.active_dir.resolve()
    bench_dir = verif / "bench"
    raw_dir = bench_dir / "raw"
    raw_dir.mkdir(parents=True, exist_ok=True)

    baseline_bin = verif / "bin/baseline-mork-metta"
    candidate_bin = verif / "bin/candidate-mork-metta"
    hol_fixture = active / "examples/holbenchmark.metta"
    warmup_fixture = active / "examples/math.metta"
    hol_expected = [
        line
        for line in (active / "tests/golden/holbenchmark.expected").read_text().splitlines()
        if not line.startswith("#")
    ]

    rustc_ver = subprocess.check_output(["rustc", "--version"], text=True).strip()
    cpu_info = ""
    for line in Path("/proc/cpuinfo").read_text().splitlines():
        if line.startswith("model name"):
            cpu_info = line.split(":", 1)[1].strip()
            break

    provenance = {
        "rustc_version": rustc_ver,
        "rustflags": os.environ.get("RUSTFLAGS", ""),
        "cpu_model": cpu_info,
        "machine": platform.machine(),
        "baseline_bin": str(baseline_bin),
        "baseline_sha256": sha256_file(baseline_bin),
        "candidate_bin": str(candidate_bin),
        "candidate_sha256": sha256_file(candidate_bin),
        "hol_fixture": str(hol_fixture),
        "hol_fixture_sha256": sha256_file(hol_fixture),
        "hol_expected": hol_expected,
    }

    samples = []
    # Warmup pair (excluded from pair statistics)
    for role, exe in (("baseline", baseline_bin), ("candidate", candidate_bin)):
        w = run_once(exe, warmup_fixture, active, 10, raw_dir, f"warmup-{role}")
        w["fixture"] = "warmup-math"
        w["pair"] = 0
        w["role"] = role
        w["cap_s"] = 10
        w["verdict"] = "PASS" if w["exit_code"] == 0 else "FAIL"
        samples.append(w)

    runs = [
        ("holbenchmark-10s", hol_fixture, 10, hol_expected, 3),
        ("holbenchmark-40s", hol_fixture, 40, hol_expected, 1),
    ]

    tsv_path = bench_dir / "results.tsv"
    with tsv_path.open("w", newline="") as f:
        writer = csv.writer(f, delimiter="\t", lineterminator="\n")
        writer.writerow(
            [
                "fixture",
                "pair",
                "role",
                "cap_s",
                "exit_code",
                "wall_s",
                "user_s",
                "sys_s",
                "cpu_s",
                "rss_kib",
                "verdict",
                "exe_sha256",
                "stdout_sha256",
                "stdout",
            ]
        )
        for w in samples:
            writer.writerow(
                [
                    w["fixture"],
                    w["pair"],
                    w["role"],
                    w["cap_s"],
                    w["exit_code"],
                    f"{w['wall_s']:.3f}",
                    f"{w['user_s']:.3f}",
                    f"{w['sys_s']:.3f}",
                    f"{w['cpu_s']:.3f}",
                    w["rss_kib"],
                    w["verdict"],
                    w["exe_sha256"][:12],
                    w["stdout_sha256"][:12],
                    "|".join(w["stdout_lines"]),
                ]
            )
        f.flush()

        for name, fixture, cap, expected, pairs in runs:
            for pair in range(1, pairs + 1):
                order = (
                    (("baseline", baseline_bin), ("candidate", candidate_bin))
                    if pair % 2 == 1
                    else (("candidate", candidate_bin), ("baseline", baseline_bin))
                )
                for role, exe in order:
                    tag = f"{name}-p{pair}-{role}"
                    rec = run_once(exe, fixture, active, cap, raw_dir, tag)
                    rec["fixture"] = name
                    rec["pair"] = pair
                    rec["role"] = role
                    rec["cap_s"] = cap
                    if rec["exit_code"] == 0 and rec["stdout_lines"] == expected:
                        verdict = "PASS"
                    elif rec["timed_out"]:
                        verdict = "TIMEOUT"
                    else:
                        verdict = "FAIL"
                    rec["verdict"] = verdict
                    samples.append(rec)
                    writer.writerow(
                        [
                            name,
                            pair,
                            role,
                            cap,
                            rec["exit_code"],
                            f"{rec['wall_s']:.3f}",
                            f"{rec['user_s']:.3f}",
                            f"{rec['sys_s']:.3f}",
                            f"{rec['cpu_s']:.3f}",
                            rec["rss_kib"],
                            verdict,
                            rec["exe_sha256"][:12],
                            rec["stdout_sha256"][:12],
                            "|".join(rec["stdout_lines"]),
                        ]
                    )
                    f.flush()
                    print(
                        f"{name}\tp{pair}\t{role}\texit={rec['exit_code']}\twall={rec['wall_s']:.3f}s\tcpu={rec['cpu_s']:.3f}s\trss={rec['rss_kib']}KiB\t{verdict}",
                        flush=True,
                    )

    (bench_dir / "results.json").write_text(
        json.dumps({"provenance": provenance, "samples": samples}, indent=2)
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
