#!/usr/bin/env python3
"""Reproducible alternating evaluation harness for Ticket 17 (callable target prototype)."""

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


def run_once(exe: Path, fixture: Path, cwd: Path, cap_s: int, out_dir: Path, tag: str) -> dict:
    stdout_path = out_dir / f"{tag}.stdout"
    stderr_path = out_dir / f"{tag}.stderr"
    argv = ["timeout", str(cap_s), str(exe), "--wam", str(fixture)]
    t0 = time.monotonic()
    with stdout_path.open("wb") as so, stderr_path.open("wb") as se:
        with subprocess.Popen(argv, cwd=cwd, stdout=so, stderr=se) as proc:
            _, status, usage = os.wait4(proc.pid, 0)
            exit_code = os.waitstatus_to_exitcode(status)
            proc.returncode = exit_code
    wall_s = time.monotonic() - t0
    stdout_text = stdout_path.read_text(errors="replace")
    stderr_text = stderr_path.read_text(errors="replace")
    return {
        "tag": tag,
        "argv": argv,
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
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--out-dir", type=Path, required=True)
    parser.add_argument("--git-rev", default="cc8207d99963e7df27ca7601e67c9ee8a59efa97")
    parser.add_argument("--image-id", default="")
    parser.add_argument("--patch-file", type=Path, default=None)
    args = parser.parse_args()

    out_dir = args.out_dir.resolve()
    if out_dir.exists():
        raise SystemExit(f"Refusing to overwrite existing output directory: {out_dir}")
    out_dir.mkdir(parents=True)
    raw_dir = out_dir / "raw"
    raw_dir.mkdir()

    trial = Path("/trial")
    repo = trial / "callable-prototype-repo"
    baseline_bin = trial / "callable-prototype/bin/baseline-mork-metta"
    candidate_bin = trial / "callable-prototype/bin/candidate-mork-metta"
    hol_fixture = repo / "examples/holbenchmark.metta"
    hol_expected = [
        line
        for line in (repo / "tests/golden/holbenchmark.expected").read_text().splitlines()
        if not line.startswith("#")
    ]
    probe_dir = trial / "diagnostics/architecture-experiments/inputs"

    probes = [
        ("holbenchmark-10s", hol_fixture, 10, hol_expected, 3),
        ("map-generic", probe_dir / "map-generic.metta", 10, ["[true]"], 3),
        ("fold-generic", probe_dir / "fold-generic.metta", 10, ["[true]"], 3),
        ("apply-generic", probe_dir / "apply-generic.metta", 10, ["[true]"], 3),
        ("poly-generic", probe_dir / "poly-generic.metta", 10, ["[true]"], 3),
        ("holbenchmark-40s", hol_fixture, 40, hol_expected, 1),
    ]

    git_rev = args.git_rev
    git_diff = args.patch_file.read_text() if args.patch_file and args.patch_file.exists() else ""
    (out_dir / "source.patch").write_text(git_diff)
    rustc_ver = subprocess.check_output(["rustc", "--version"], text=True).strip()
    cpu_info = ""
    for line in Path("/proc/cpuinfo").read_text().splitlines():
        if line.startswith("model name"):
            cpu_info = line.split(":", 1)[1].strip()
            break

    provenance = {
        "image_id": args.image_id,
        "git_rev": git_rev,
        "core_pin": "82d2901fbfd72a4cdb905237edfa822bfff82127",
        "rustc_version": rustc_ver,
        "rustflags": os.environ.get("RUSTFLAGS", ""),
        "cpu_model": cpu_info,
        "machine": platform.machine(),
        "baseline_bin": str(baseline_bin),
        "baseline_sha256": sha256_file(baseline_bin),
        "candidate_bin": str(candidate_bin),
        "candidate_sha256": sha256_file(candidate_bin),
        "patch_sha256": hashlib.sha256(git_diff.encode()).hexdigest(),
        "fixtures": {
            name: {
                "path": str(path),
                "sha256": sha256_file(path),
                "cap_s": cap,
                "expected": exp,
                "pairs": pairs,
            }
            for name, path, cap, exp, pairs in probes
        },
    }

    samples = []
    # Warmup (excluded from pair statistics)
    for role, exe in (("baseline", baseline_bin), ("candidate", candidate_bin)):
        w = run_once(exe, probe_dir / "map-generic.metta", repo, 10, raw_dir, f"warmup-{role}")
        w["fixture"] = "warmup-map-generic"
        w["pair"] = 0
        w["role"] = role
        w["verdict"] = "PASS" if w["exit_code"] == 0 and w["stdout_lines"] == ["[true]"] else "FAIL"
        samples.append(w)

    tsv_path = out_dir / "results.tsv"
    with tsv_path.open("w", newline="") as f:
        writer = csv.writer(f, delimiter="\t", lineterminator="\n")
        writer.writerow(
            ["fixture", "pair", "role", "cap_s", "exit_code", "wall_s", "user_s", "sys_s", "cpu_s", "rss_kib", "verdict", "stdout"]
        )
        for w in samples:
            writer.writerow(
                [w["fixture"], w["pair"], w["role"], 10, w["exit_code"], f"{w['wall_s']:.3f}", f"{w['user_s']:.3f}", f"{w['sys_s']:.3f}", f"{w['cpu_s']:.3f}", w["rss_kib"], w["verdict"], "|".join(w["stdout_lines"])]
            )
        f.flush()

        for name, fixture, cap, expected, pairs in probes:
            for pair in range(1, pairs + 1):
                order = (("baseline", baseline_bin), ("candidate", candidate_bin)) if pair % 2 == 1 else (("candidate", candidate_bin), ("baseline", baseline_bin))
                for role, exe in order:
                    tag = f"{name}-p{pair}-{role}"
                    rec = run_once(exe, fixture, repo, cap, raw_dir, tag)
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
                        [name, pair, role, cap, rec["exit_code"], f"{rec['wall_s']:.3f}", f"{rec['user_s']:.3f}", f"{rec['sys_s']:.3f}", f"{rec['cpu_s']:.3f}", rec["rss_kib"], verdict, "|".join(rec["stdout_lines"])]
                    )
                    f.flush()
                    print(f"{name}\tp{pair}\t{role}\texit={rec['exit_code']}\twall={rec['wall_s']:.3f}s\tcpu={rec['cpu_s']:.3f}s\trss={rec['rss_kib']}KiB\t{verdict}", flush=True)

    (out_dir / "results.json").write_text(json.dumps({"provenance": provenance, "samples": samples}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
