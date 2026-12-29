#!/usr/bin/env python3
"""Independent Ticket 21 benchmark runner (baseline, a_only, b_only, a_plus_b)."""

import csv
import hashlib
import json
import os
import platform
import subprocess
import threading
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
    argv = [str(exe), "--wam", str(fixture)]
    timed_out = threading.Event()

    with stdout_path.open("wb") as so, stderr_path.open("wb") as se:
        t0 = time.monotonic()
        proc = subprocess.Popen(argv, cwd=cwd, stdout=so, stderr=se)

        def on_timeout() -> None:
            timed_out.set()
            try:
                proc.kill()
            except ProcessLookupError:
                pass

        timer = threading.Timer(cap_s, on_timeout)
        timer.start()
        try:
            _, status, usage = os.wait4(proc.pid, 0)
        finally:
            timer.cancel()
        wall_s = time.monotonic() - t0
        if timed_out.is_set():
            exit_code = 124
        else:
            exit_code = os.waitstatus_to_exitcode(status)
        proc.returncode = exit_code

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
        "timed_out": timed_out.is_set(),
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
    bench_dir = Path("/bench")
    bin_dir = bench_dir / "bin"
    fixtures_dir = bench_dir / "fixtures"
    raw_dir = bench_dir / "raw"
    raw_dir.mkdir(parents=True, exist_ok=True)

    configs = {
        "baseline": bin_dir / "mork-metta-baseline",
        "a_only": bin_dir / "mork-metta-a_only",
        "b_only": bin_dir / "mork-metta-b_only",
        "a_plus_b": bin_dir / "mork-metta-a_plus_b",
    }
    candidates = ["a_only", "b_only", "a_plus_b"]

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
        "binaries": {k: sha256_file(v) for k, v in configs.items()},
        "fixtures": {
            p.name: sha256_file(p)
            for p in sorted(fixtures_dir.iterdir())
            if p.is_file()
        },
    }

    samples = []

    # 1. Warmup on all 4 binaries (excluded from pair statistics)
    warmup_fixture = fixtures_dir / "startup-probe.metta"
    for role, exe in configs.items():
        w = run_once(exe, warmup_fixture, bench_dir, 10, raw_dir, f"warmup-{role}")
        w["fixture_id"] = "warmup-startup"
        w["pair_group"] = "warmup"
        w["pair"] = 0
        w["role"] = role
        w["cap_s"] = 10
        w["verdict"] = "PASS" if (w["exit_code"] == 0 and w["stdout_lines"] == ["[true]"]) else "FAIL"
        samples.append(w)
        print(
            f"warmup\t{role}\texit={w['exit_code']}\twall={w['wall_s']:.3f}s\tcpu={w['cpu_s']:.3f}s\trss={w['rss_kib']}KiB\t{w['verdict']}",
            flush=True,
        )

    # 2. Sanity check on literal probe ground.metta (expected ExceededMaxArity error in cc8207d)
    lit_fixture = fixtures_dir / "probe-ground-literal.metta"
    for role, exe in configs.items():
        s = run_once(exe, lit_fixture, bench_dir, 10, raw_dir, f"sanity-literal-{role}")
        s["fixture_id"] = "probe-ground-literal"
        s["pair_group"] = "sanity"
        s["pair"] = 0
        s["role"] = role
        s["cap_s"] = 10
        s["verdict"] = "ERR_EXPECTED" if s["exit_code"] == 1 else "UNEXPECTED"
        samples.append(s)
        print(
            f"sanity-literal\t{role}\texit={s['exit_code']}\twall={s['wall_s']:.3f}s\tstderr={s['stderr'].strip()}",
            flush=True,
        )

    # 3. Alternating pairs: baseline vs each candidate (3 pairs each)
    runs = [
        ("peano-k150", fixtures_dir / "peano-k150.metta", 90, ["[true]"], 3),
        ("peano-k300-90s", fixtures_dir / "peano-k300.metta", 90, ["[true]"], 3),
        ("peano-k300-10s", fixtures_dir / "peano-k300.metta", 10, ["[true]"], 3),
        ("peano-ground-hit", fixtures_dir / "peano-ground-hit.metta", 60, ["[done]"], 3),
        ("peano-ground-miss", fixtures_dir / "peano-ground-miss.metta", 60, ["[done]"], 3),
        ("peano-var-snapshot", fixtures_dir / "peano-var-snapshot.metta", 60, ["[done]"], 3),
        ("probe-runtime", fixtures_dir / "probe-runtime.metta", 30, ["[true]", "[true]", "[done]"], 3),
        ("probe-runtime150", fixtures_dir / "probe-runtime150.metta", 60, ["[true]", "[true]", "[done]"], 3),
        ("probe-loop150", fixtures_dir / "probe-loop150.metta", 30, ["[true]", "[true]", "[done]"], 3),
    ]

    tsv_path = bench_dir / "results.tsv"
    mismatches = []

    with tsv_path.open("w", newline="") as f:
        writer = csv.writer(f, delimiter="\t", lineterminator="\n")
        writer.writerow(
            [
                "fixture",
                "pair_group",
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
        for s in samples:
            writer.writerow(
                [
                    s["fixture_id"],
                    s["pair_group"],
                    s["pair"],
                    s["role"],
                    s["cap_s"],
                    s["exit_code"],
                    f"{s['wall_s']:.3f}",
                    f"{s['user_s']:.3f}",
                    f"{s['sys_s']:.3f}",
                    f"{s['cpu_s']:.3f}",
                    s["rss_kib"],
                    s["verdict"],
                    s["exe_sha256"][:12],
                    s["fixture_sha256"][:12],
                    s["stdout_sha256"][:12],
                    s["stderr_sha256"][:12],
                    "|".join(s["stdout_lines"]),
                ]
            )
        f.flush()

        for cand in candidates:
            for name, fixture, cap, expected, pairs in runs:
                for pair in range(1, pairs + 1):
                    order = (
                        (("baseline", configs["baseline"]), (cand, configs[cand]))
                        if pair % 2 == 1
                        else ((cand, configs[cand]), ("baseline", configs["baseline"]))
                    )
                    pair_recs = {}
                    for role, exe in order:
                        tag = f"{name}-vs-{cand}-p{pair}-{role}"
                        rec = run_once(exe, fixture, bench_dir, cap, raw_dir, tag)
                        rec["fixture_id"] = name
                        rec["pair_group"] = f"vs_{cand}"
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
                        pair_recs[role] = rec
                        writer.writerow(
                            [
                                name,
                                f"vs_{cand}",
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
                            f"{name}\tvs_{cand}\tp{pair}\t{role}\texit={rec['exit_code']}\twall={rec['wall_s']:.3f}s\tcpu={rec['cpu_s']:.3f}s\trss={rec['rss_kib']}KiB\t{verdict}",
                            flush=True,
                        )

                    b_rec = pair_recs["baseline"]
                    c_rec = pair_recs[cand]
                    if not (b_rec["timed_out"] or c_rec["timed_out"]):
                        if (
                            b_rec["exit_code"] != c_rec["exit_code"]
                            or b_rec["stdout_sha256"] != c_rec["stdout_sha256"]
                            or b_rec["stderr_sha256"] != c_rec["stderr_sha256"]
                        ):
                            mismatches.append(
                                {
                                    "fixture": name,
                                    "candidate": cand,
                                    "pair": pair,
                                    "baseline_exit": b_rec["exit_code"],
                                    "candidate_exit": c_rec["exit_code"],
                                    "baseline_stdout": b_rec["stdout_sha256"],
                                    "candidate_stdout": c_rec["stdout_sha256"],
                                    "baseline_stderr": b_rec["stderr_sha256"],
                                    "candidate_stderr": c_rec["stderr_sha256"],
                                }
                            )
                            print(
                                f"PARITY MISMATCH: {name} vs_{cand} p{pair}",
                                flush=True,
                            )

    (bench_dir / "results.json").write_text(
        json.dumps({"provenance": provenance, "mismatches": mismatches, "samples": samples}, indent=2)
    )
    print(f"Done. Total samples={len(samples)}, mismatches={len(mismatches)}", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
