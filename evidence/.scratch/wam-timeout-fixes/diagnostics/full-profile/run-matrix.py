#!/usr/bin/env python3
"""Ticket 16 alternating WAM phase-profiling matrix runner.

Uses the single-child GNU timeout + os.wait4 capture path from
callable-prototype/eval.py. Preserves raw stdout/stderr, exact argv,
exit codes, wall/user/system time, peak RSS, binary provenance,
and parsed stderr phase checkpoints.
"""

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


def parse_prof_stderr(stderr_text: str) -> dict:
    """Extract the last PROF_FINAL or PROF_CHECKPOINT plus form/hyperpose events."""
    last_final = None
    last_checkpoint = None
    eval_forms = []
    hp_rounds = []
    hp_branches = []
    other_lines = []

    for line in stderr_text.splitlines():
        if line.startswith("PROF_FINAL "):
            try:
                last_final = json.loads(line[len("PROF_FINAL "):])
            except json.JSONDecodeError:
                other_lines.append(line)
        elif line.startswith("PROF_CHECKPOINT "):
            try:
                last_checkpoint = json.loads(line[len("PROF_CHECKPOINT "):])
            except json.JSONDecodeError:
                other_lines.append(line)
        elif line.startswith("PROF_EVAL_FORM "):
            try:
                eval_forms.append(json.loads(line[len("PROF_EVAL_FORM "):]))
            except json.JSONDecodeError:
                other_lines.append(line)
        elif line.startswith("PROF_HP_ROUND "):
            try:
                hp_rounds.append(json.loads(line[len("PROF_HP_ROUND "):]))
            except json.JSONDecodeError:
                other_lines.append(line)
        elif line.startswith("PROF_HP_BRANCH "):
            try:
                hp_branches.append(json.loads(line[len("PROF_HP_BRANCH "):]))
            except json.JSONDecodeError:
                other_lines.append(line)
        elif line.strip():
            other_lines.append(line)

    if last_final is not None:
        snapshot_kind = "final"
        snapshot = last_final
    elif last_checkpoint is not None:
        snapshot_kind = "checkpoint"
        snapshot = last_checkpoint
    else:
        snapshot_kind = "none"
        snapshot = None

    return {
        "snapshot_kind": snapshot_kind,
        "snapshot": snapshot,
        "eval_forms": eval_forms,
        "hp_rounds": hp_rounds,
        "hp_branches": hp_branches,
        "other_stderr": other_lines,
    }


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
    stdout_bytes = stdout_path.read_bytes()
    stderr_text = stderr_path.read_text(errors="replace")
    stdout_text = stdout_bytes.decode("utf-8", errors="replace")
    prof = parse_prof_stderr(stderr_text)
    return {
        "tag": tag,
        "argv": argv,
        "cwd": str(cwd),
        "exit_code": exit_code,
        "timed_out": exit_code == 124,
        "incomplete": exit_code != 0,
        "wall_s": round(wall_s, 6),
        "user_s": round(usage.ru_utime, 6),
        "sys_s": round(usage.ru_stime, 6),
        "cpu_s": round(usage.ru_utime + usage.ru_stime, 6),
        "rss_kib": usage.ru_maxrss,
        "stdout_path": str(stdout_path),
        "stderr_path": str(stderr_path),
        "stdout_sha256": hashlib.sha256(stdout_bytes).hexdigest(),
        "stdout_lines": stdout_text.splitlines(),
        "prof": prof,
    }


def cpu_model() -> str:
    try:
        for line in Path("/proc/cpuinfo").read_text().splitlines():
            if line.startswith("model name"):
                return line.split(":", 1)[1].strip()
    except OSError:
        pass
    return "unknown"


def main() -> int:
    parser = argparse.ArgumentParser(description="Ticket 16 alternating WAM phase-profile runner")
    parser.add_argument("--plain", type=Path, required=True, help="Path to plain binary")
    parser.add_argument("--instrumented", type=Path, required=True, help="Path to instrumented binary")
    parser.add_argument("--manifest", type=Path, required=True, help="Path to fixture manifest JSON")
    parser.add_argument("--output-dir", type=Path, required=True, help="Fresh output directory")
    parser.add_argument("--provenance", type=Path, default=None, help="Optional provenance JSON per role")
    args = parser.parse_args()

    plain_bin = args.plain.resolve()
    inst_bin = args.instrumented.resolve()
    manifest_path = args.manifest.resolve()
    out_dir = args.output_dir.resolve()

    if not plain_bin.is_file():
        raise SystemExit(f"Plain binary not found: {plain_bin}")
    if not inst_bin.is_file():
        raise SystemExit(f"Instrumented binary not found: {inst_bin}")
    if not manifest_path.is_file():
        raise SystemExit(f"Manifest not found: {manifest_path}")
    if out_dir.exists():
        raise SystemExit(f"Refusing to overwrite existing output directory: {out_dir}")

    manifest = json.loads(manifest_path.read_text())
    manifest_dir = manifest_path.parent
    fixtures = manifest["fixtures"]
    seen_ids = set()
    resolved_fixtures = []
    for fx in fixtures:
        fid = fx["id"]
        if fid in seen_ids:
            raise SystemExit(f"Duplicate fixture id in manifest: {fid}")
        seen_ids.add(fid)
        fpath = (manifest_dir / fx["path"]).resolve()
        if not fpath.is_file():
            raise SystemExit(f"Fixture file not found for {fid}: {fpath}")
        fcwd = (manifest_dir / fx["cwd"]).resolve() if "cwd" in fx else manifest_dir
        resolved_fixtures.append({
            "id": fid,
            "group": fx.get("group", ""),
            "path": fpath,
            "sha256": sha256_file(fpath),
            "cap_s": int(fx["cap_s"]),
            "pairs": int(fx.get("pairs", 3)),
            "cwd": fcwd,
            "notes": fx.get("notes", ""),
        })

    warmup_rel = manifest.get("warmup_fixture")
    if warmup_rel:
        warmup_path = (manifest_dir / warmup_rel).resolve()
    else:
        warmup_path = resolved_fixtures[0]["path"]
    warmup_cap_s = int(manifest.get("warmup_cap_s", 10))
    warmup_cwd = resolved_fixtures[0]["cwd"]

    out_dir.mkdir(parents=True)
    raw_dir = out_dir / "raw"
    raw_dir.mkdir()

    role_prov = {}
    if args.provenance and args.provenance.is_file():
        role_prov = json.loads(args.provenance.read_text())

    rustc_ver = subprocess.check_output(["rustc", "--version"], text=True).strip()
    provenance = {
        "runner": str(Path(__file__).resolve()),
        "manifest_path": str(manifest_path),
        "manifest_sha256": sha256_file(manifest_path),
        "rustc_version": rustc_ver,
        "rustflags": os.environ.get("RUSTFLAGS", ""),
        "cpu_model": cpu_model(),
        "machine": platform.machine(),
        "roles": {
            "plain": {
                "binary": str(plain_bin),
                "sha256": sha256_file(plain_bin),
                **role_prov.get("plain", {}),
            },
            "instrumented": {
                "binary": str(inst_bin),
                "sha256": sha256_file(inst_bin),
                **role_prov.get("instrumented", {}),
            },
        },
        "fixtures": {
            fx["id"]: {
                "group": fx["group"],
                "path": str(fx["path"]),
                "sha256": fx["sha256"],
                "cap_s": fx["cap_s"],
                "pairs": fx["pairs"],
                "cwd": str(fx["cwd"]),
                "notes": fx["notes"],
            }
            for fx in resolved_fixtures
        },
    }

    samples = []
    pair_comparisons = []

    tsv_path = out_dir / "results.tsv"
    with tsv_path.open("w", newline="") as f:
        writer = csv.writer(f, delimiter="\t", lineterminator="\n")
        writer.writerow([
            "fixture",
            "group",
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
            "snapshot_kind",
            "stdout_sha256",
            "stdout",
        ])

        for role, exe in (("plain", plain_bin), ("instrumented", inst_bin)):
            w = run_once(exe, warmup_path, warmup_cwd, warmup_cap_s, raw_dir, f"warmup-{role}")
            w["fixture"] = "warmup"
            w["group"] = "warmup"
            w["pair"] = 0
            w["role"] = role
            w["cap_s"] = warmup_cap_s
            w["verdict"] = "PASS" if w["exit_code"] == 0 else ("TIMEOUT" if w["timed_out"] else "FAIL")
            samples.append(w)
            writer.writerow([
                w["fixture"], w["group"], w["pair"], w["role"], w["cap_s"],
                w["exit_code"], f"{w['wall_s']:.6f}", f"{w['user_s']:.6f}",
                f"{w['sys_s']:.6f}", f"{w['cpu_s']:.6f}", w["rss_kib"],
                w["verdict"], w["prof"]["snapshot_kind"], w["stdout_sha256"],
                "|".join(w["stdout_lines"]),
            ])
            f.flush()
            print(
                f"warmup\tp0\t{role}\texit={w['exit_code']}\twall={w['wall_s']:.3f}s\t"
                f"cpu={w['cpu_s']:.3f}s\trss={w['rss_kib']}KiB\t{w['verdict']}\t"
                f"snap={w['prof']['snapshot_kind']}",
                flush=True,
            )

        for fx in resolved_fixtures:
            fid = fx["id"]
            for pair in range(1, fx["pairs"] + 1):
                order = (
                    (("plain", plain_bin), ("instrumented", inst_bin))
                    if pair % 2 == 1
                    else (("instrumented", inst_bin), ("plain", plain_bin))
                )
                pair_recs = {}
                for role, exe in order:
                    tag = f"{fid}-p{pair}-{role}"
                    rec = run_once(exe, fx["path"], fx["cwd"], fx["cap_s"], raw_dir, tag)
                    rec["fixture"] = fid
                    rec["group"] = fx["group"]
                    rec["pair"] = pair
                    rec["role"] = role
                    rec["cap_s"] = fx["cap_s"]
                    if rec["exit_code"] == 0:
                        verdict = "PASS"
                    elif rec["timed_out"]:
                        verdict = "TIMEOUT"
                    else:
                        verdict = "FAIL"
                    rec["verdict"] = verdict
                    samples.append(rec)
                    pair_recs[role] = rec
                    writer.writerow([
                        fid, fx["group"], pair, role, fx["cap_s"],
                        rec["exit_code"], f"{rec['wall_s']:.6f}", f"{rec['user_s']:.6f}",
                        f"{rec['sys_s']:.6f}", f"{rec['cpu_s']:.6f}", rec["rss_kib"],
                        verdict, rec["prof"]["snapshot_kind"], rec["stdout_sha256"],
                        "|".join(rec["stdout_lines"]),
                    ])
                    f.flush()
                    print(
                        f"{fid}\tp{pair}\t{role}\texit={rec['exit_code']}\twall={rec['wall_s']:.3f}s\t"
                        f"cpu={rec['cpu_s']:.3f}s\trss={rec['rss_kib']}KiB\t{verdict}\t"
                        f"snap={rec['prof']['snapshot_kind']}",
                        flush=True,
                    )

                p_rec = pair_recs["plain"]
                i_rec = pair_recs["instrumented"]
                both_completed = (p_rec["exit_code"] == 0 and i_rec["exit_code"] == 0)
                stdout_equal = (
                    p_rec["stdout_sha256"] == i_rec["stdout_sha256"]
                    if both_completed
                    else None
                )
                pair_comparisons.append({
                    "fixture": fid,
                    "pair": pair,
                    "plain_exit": p_rec["exit_code"],
                    "inst_exit": i_rec["exit_code"],
                    "both_completed": both_completed,
                    "stdout_equal": stdout_equal,
                    "plain_wall_s": p_rec["wall_s"],
                    "inst_wall_s": i_rec["wall_s"],
                    "overhead_wall_s": round(i_rec["wall_s"] - p_rec["wall_s"], 6),
                    "overhead_pct": (
                        round((i_rec["wall_s"] - p_rec["wall_s"]) / p_rec["wall_s"] * 100.0, 2)
                        if p_rec["wall_s"] > 0 and both_completed
                        else None
                    ),
                })

    results = {
        "provenance": provenance,
        "samples": samples,
        "pair_comparisons": pair_comparisons,
    }
    (out_dir / "results.json").write_text(json.dumps(results, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
