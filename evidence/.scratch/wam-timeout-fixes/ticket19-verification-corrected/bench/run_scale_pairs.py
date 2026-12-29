#!/usr/bin/env python3
"""Independent Ticket 19 corrected scale verification runner."""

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
        "fixture": str(fixture),
        "fixture_sha256": sha256_file(fixture),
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
    verif = Path("/verif")
    bench_dir = verif / "bench"
    fixtures_dir = bench_dir / "fixtures"
    raw_dir = bench_dir / "raw"
    raw_dir.mkdir(parents=True, exist_ok=True)

    baseline_bin = verif / "bin/baseline-mork-metta"
    candidate_bin = verif / "bin/candidate-mork-metta"

    scale_write_100k = fixtures_dir / "scale-write-100k.metta"
    scale_write_1m = fixtures_dir / "scale-write-1m.metta"
    scale_orig = fixtures_dir / "scale-original.metta"
    warmup_fixture = fixtures_dir / "warmup-math.metta"

    write_expected = ["[done]", "[true]"]
    scale_expected = [
        line
        for line in (fixtures_dir / "scale.expected").read_text().splitlines()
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
        "fixtures": {
            p.name: sha256_file(p)
            for p in sorted(fixtures_dir.iterdir())
            if p.is_file()
        },
        "write_expected": write_expected,
        "scale_expected": scale_expected,
    }

    samples = []
    # Warmup pair (excluded from pair statistics)
    for role, exe in (("baseline", baseline_bin), ("candidate", candidate_bin)):
        w = run_once(exe, warmup_fixture, verif, 10, raw_dir, f"warmup-{role}")
        w["fixture_id"] = "warmup-math"
        w["pair"] = 0
        w["role"] = role
        w["cap_s"] = 10
        w["verdict"] = "PASS" if w["exit_code"] == 0 else "FAIL"
        samples.append(w)

    runs = [
        ("scale-write-100k", scale_write_100k, 120, write_expected, 3),
        ("scale-write-1m", scale_write_1m, 120, write_expected, 3),
        ("scale-original-10s", scale_orig, 10, scale_expected, 3),
        ("scale-original-60s", scale_orig, 60, scale_expected, 3),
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
                "fixture_sha256",
                "stdout_sha256",
                "stderr_sha256",
                "stdout",
            ]
        )
        for w in samples:
            writer.writerow(
                [
                    w["fixture_id"],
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
                    w["fixture_sha256"][:12],
                    w["stdout_sha256"][:12],
                    w["stderr_sha256"][:12],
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
                    rec = run_once(exe, fixture, verif, cap, raw_dir, tag)
                    rec["fixture_id"] = name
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
                            rec["fixture_sha256"][:12],
                            rec["stdout_sha256"][:12],
                            rec["stderr_sha256"][:12],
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
