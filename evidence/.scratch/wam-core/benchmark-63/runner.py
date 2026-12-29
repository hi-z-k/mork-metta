#!/usr/bin/env python3
"""Paired VM vs WAM benchmark runner implementing PROTOCOL.md (Ticket 64 / 66)."""

from __future__ import annotations

import argparse
import contextlib
import csv
import hashlib
import json
import math
import os
import platform
import select
import signal
import subprocess
import sys
import tempfile
import threading
import time
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import checker


TSV_HEADER = [
    "case_id",
    "sample_kind",
    "is_warmup",
    "group",
    "category",
    "pair",
    "order_mode",
    "backend",
    "cap_s",
    "exit_code",
    "timed_out",
    "termination_signal",
    "verdict",
    "ok",
    "wall_s",
    "user_s",
    "sys_s",
    "cpu_s",
    "rss_kib",
    "loadavg_1m_pre",
    "stdout_sha256",
    "detail",
]


def sha256_file(path: Path) -> str:
    """Compute SHA-256 hex digest of a file."""
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def read_loadavg() -> tuple[float, float, float]:
    """Read 1m/5m/15m load averages from /proc/loadavg."""
    parts = Path("/proc/loadavg").read_text().split()
    return float(parts[0]), float(parts[1]), float(parts[2])


def read_governor() -> str:
    """Read CPU0 frequency scaling governor if exposed."""
    gov = Path("/sys/devices/system/cpu/cpu0/cpufreq/scaling_governor")
    return gov.read_text().strip() if gov.exists() else "unknown"


@contextlib.contextmanager
def _block_interrupt_signals():
    """Temporarily block SIGTERM and SIGINT during critical cleanup or atomic persistence."""
    sigs = {signal.SIGTERM, signal.SIGINT}
    old_mask = signal.pthread_sigmask(signal.SIG_BLOCK, sigs)
    try:
        yield
    finally:
        signal.pthread_sigmask(signal.SIG_SETMASK, old_mask)


def atomic_write_json(path: Path, payload: dict) -> None:
    """Write JSON atomically via temporary file and os.replace."""
    tmp_path = path.with_name(f".{path.name}.tmp.{os.getpid()}")
    with _block_interrupt_signals():
        tmp_path.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
        os.replace(tmp_path, path)


def verify_input_file(
    path: Path,
    expected_sha256: str,
    expected_byte_len: int | None,
    label: str,
) -> None:
    """Verify existence, byte length, and SHA-256 digest of an input file."""
    if not path.is_file():
        raise SystemExit(f"Missing {label}: {path}")
    if expected_byte_len is not None:
        actual_len = path.stat().st_size
        if actual_len != expected_byte_len:
            raise SystemExit(
                f"Input byte_len mismatch for {label} ({path}): "
                f"expected {expected_byte_len}, got {actual_len}"
            )
    actual_sha = sha256_file(path)
    if actual_sha != expected_sha256:
        raise SystemExit(
            f"Input SHA-256 mismatch for {label} ({path}): "
            f"expected {expected_sha256}, got {actual_sha}"
        )


def verify_case_inputs(case: dict, bin_path: Path) -> None:
    """Verify primary input, auxiliary/helper inputs, warmup inputs, and direct binary commands."""
    cid = case["id"]
    primary_path = Path(case["container_path"])
    verify_input_file(primary_path, case["sha256"], case.get("byte_len"), f"case {cid}")

    for idx, aux in enumerate(case.get("auxiliary_inputs", [])):
        role = aux.get("role", f"aux_{idx}")
        verify_input_file(
            Path(aux["container_path"]),
            aux["sha256"],
            aux.get("byte_len"),
            f"case {cid} auxiliary ({role})",
        )

    if case.get("warmup_input"):
        wu = case["warmup_input"]
        verify_input_file(
            Path(wu["container_path"]),
            wu["sha256"],
            wu.get("byte_len"),
            f"case {cid} warmup_input",
        )

    for backend in ("vm", "wam"):
        argv = case["commands"][backend]
        if not argv or argv[0] != str(bin_path):
            raise SystemExit(
                f"Case {cid} ({backend}) command must execute pinned binary directly "
                f"({bin_path}), got: {argv!r}"
            )
        if str(primary_path) not in argv:
            raise SystemExit(
                f"Case {cid} ({backend}) command does not reference verified input "
                f"{primary_path}: {argv!r}"
            )


def _kill_pg_quiet(pgid: int, sig: int) -> None:
    """Send signal to process group, ignoring ESRCH if already exited."""
    try:
        os.killpg(pgid, sig)
    except ProcessLookupError:
        pass


def _poll_pidfd_until(
    pid: int,
    poller: select.poll,
    deadline: float,
) -> tuple[int, os.struct_rusage] | None:
    """Wait via pidfd poller until child pid is reaped by wait4 or monotonic deadline passes."""
    while True:
        pid_done, status, usage = os.wait4(pid, os.WNOHANG)
        if pid_done != 0:
            return status, usage
        rem_s = deadline - time.monotonic()
        if rem_s <= 0:
            return None
        if poller.poll(max(1, math.ceil(rem_s * 1000.0))):
            pid_done, status, usage = os.wait4(pid, os.WNOHANG)
            if pid_done != 0:
                return status, usage
            rem_s = deadline - time.monotonic()
            if rem_s > 0:
                time.sleep(min(0.005, rem_s))


def _wait_with_pidfd(
    pid: int,
    pgid: int,
    deadline: float,
    kill_grace_s: float,
) -> tuple[int, os.struct_rusage, bool, str | None]:
    """Wait for child via pidfd_open + poll, enforcing deadline with SIGTERM -> SIGKILL pgid termination."""
    pidfd = os.pidfd_open(pid)
    try:
        poller = select.poll()
        poller.register(pidfd, select.POLLIN)

        reaped = _poll_pidfd_until(pid, poller, deadline)
        if reaped is not None:
            status, usage = reaped
            _kill_pg_quiet(pgid, signal.SIGKILL)
            return status, usage, False, None

        timed_out = True
        termination_signal = "SIGTERM"
        _kill_pg_quiet(pgid, signal.SIGTERM)

        grace_deadline = time.monotonic() + kill_grace_s
        reaped = _poll_pidfd_until(pid, poller, grace_deadline)
        if reaped is not None:
            status, usage = reaped
            _kill_pg_quiet(pgid, signal.SIGKILL)
            return status, usage, timed_out, termination_signal

        termination_signal = "SIGKILL"
        _kill_pg_quiet(pgid, signal.SIGKILL)
        _, status, usage = os.wait4(pid, 0)
        _kill_pg_quiet(pgid, signal.SIGKILL)
        return status, usage, timed_out, termination_signal
    finally:
        os.close(pidfd)


def _wait_with_polling(
    pid: int,
    pgid: int,
    deadline: float,
    kill_grace_s: float,
) -> tuple[int, os.struct_rusage, bool, str | None]:
    """Fallback wait4(WNOHANG) loop when pidfd_open is unavailable."""
    while True:
        pid_done, status, usage = os.wait4(pid, os.WNOHANG)
        if pid_done != 0:
            _kill_pg_quiet(pgid, signal.SIGKILL)
            return status, usage, False, None
        rem_s = deadline - time.monotonic()
        if rem_s <= 0:
            break
        time.sleep(min(0.005, rem_s))

    timed_out = True
    termination_signal = "SIGTERM"
    _kill_pg_quiet(pgid, signal.SIGTERM)
    grace_deadline = time.monotonic() + kill_grace_s
    while True:
        pid_done, status, usage = os.wait4(pid, os.WNOHANG)
        if pid_done != 0:
            _kill_pg_quiet(pgid, signal.SIGKILL)
            return status, usage, timed_out, termination_signal
        rem_s = grace_deadline - time.monotonic()
        if rem_s <= 0:
            break
        time.sleep(min(0.005, rem_s))

    termination_signal = "SIGKILL"
    _kill_pg_quiet(pgid, signal.SIGKILL)
    _, status, usage = os.wait4(pid, 0)
    _kill_pg_quiet(pgid, signal.SIGKILL)
    return status, usage, timed_out, termination_signal


def _terminate_and_reap_pg(
    proc: subprocess.Popen,
    pgid: int,
    kill_grace_s: float,
) -> None:
    """Terminate and reap an active child process group promptly on interruption."""
    with _block_interrupt_signals():
        if proc.returncode is not None:
            _kill_pg_quiet(pgid, signal.SIGKILL)
            return

        try:
            pid_done, status = os.waitpid(proc.pid, os.WNOHANG)
        except ChildProcessError:
            _kill_pg_quiet(pgid, signal.SIGKILL)
            proc.returncode = -signal.SIGKILL
            return

        if pid_done != 0:
            _kill_pg_quiet(pgid, signal.SIGKILL)
            proc.returncode = os.waitstatus_to_exitcode(status)
            return

        _kill_pg_quiet(pgid, signal.SIGTERM)
        grace_s = min(max(kill_grace_s, 0.0), 0.15)
        grace_deadline = time.monotonic() + grace_s
        while True:
            try:
                pid_done, status = os.waitpid(proc.pid, os.WNOHANG)
            except ChildProcessError:
                _kill_pg_quiet(pgid, signal.SIGKILL)
                proc.returncode = -signal.SIGKILL
                return
            if pid_done != 0:
                _kill_pg_quiet(pgid, signal.SIGKILL)
                proc.returncode = os.waitstatus_to_exitcode(status)
                return
            rem_s = grace_deadline - time.monotonic()
            if rem_s <= 0:
                break
            time.sleep(min(0.005, rem_s))

        _kill_pg_quiet(pgid, signal.SIGKILL)
        try:
            _, status = os.waitpid(proc.pid, 0)
            proc.returncode = os.waitstatus_to_exitcode(status)
        except ChildProcessError:
            proc.returncode = -signal.SIGKILL
        _kill_pg_quiet(pgid, signal.SIGKILL)


def run_once(
    argv: list[str],
    cwd: Path,
    raw_dir: Path,
    tag: str,
    *,
    cap_s: float,
    kill_grace_s: float = 5.0,
    cpu_affinity: list[int] | tuple[int, ...] | set[int] = (0,),
) -> dict:
    """Execute one binary invocation directly in its own process group with CPU affinity and wait4 accounting."""
    so_path = raw_dir / f"{tag}.stdout"
    se_path = raw_dir / f"{tag}.stderr"
    cpu_set = set(cpu_affinity)
    load1, load5, load15 = read_loadavg()

    def _preexec() -> None:
        os.setpgid(0, 0)
        if cpu_set:
            os.sched_setaffinity(0, cpu_set)

    t0 = time.monotonic()
    deadline = t0 + cap_s
    with so_path.open("wb") as so, se_path.open("wb") as se:
        with subprocess.Popen(argv, cwd=cwd, stdout=so, stderr=se, preexec_fn=_preexec) as proc:
            try:
                pgid = proc.pid
                try:
                    status, usage, timed_out, term_sig = _wait_with_pidfd(
                        proc.pid, pgid, deadline, kill_grace_s
                    )
                except (AttributeError, OSError):
                    status, usage, timed_out, term_sig = _wait_with_polling(
                        proc.pid, pgid, deadline, kill_grace_s
                    )
                exit_code = os.waitstatus_to_exitcode(status)
                proc.returncode = exit_code
            except BaseException:
                _terminate_and_reap_pg(proc, proc.pid, kill_grace_s)
                raise

    wall_s = time.monotonic() - t0
    stdout_bytes = so_path.read_bytes()
    stderr_text = se_path.read_text(errors="replace")
    stdout_text = stdout_bytes.decode("utf-8", errors="replace")
    return {
        "tag": tag,
        "argv": list(argv),
        "cwd": str(cwd),
        "cap_s": cap_s,
        "kill_grace_s": kill_grace_s,
        "cpu_affinity": sorted(cpu_set),
        "exit_code": exit_code,
        "timed_out": timed_out,
        "termination_signal": term_sig,
        "wall_s": round(wall_s, 6),
        "user_s": round(usage.ru_utime, 6),
        "sys_s": round(usage.ru_stime, 6),
        "cpu_s": round(usage.ru_utime + usage.ru_stime, 6),
        "rss_kib": usage.ru_maxrss,
        "ru_minflt": usage.ru_minflt,
        "ru_majflt": usage.ru_majflt,
        "ru_nvcsw": usage.ru_nvcsw,
        "ru_nivcsw": usage.ru_nivcsw,
        "loadavg_1m_pre": load1,
        "loadavg_5m_pre": load5,
        "loadavg_15m_pre": load15,
        "stdout_path": str(so_path),
        "stderr_path": str(se_path),
        "stdout_sha256": hashlib.sha256(stdout_bytes).hexdigest(),
        "stdout_bytes": len(stdout_bytes),
        "stdout_text": stdout_text,
        "stderr_text": stderr_text,
    }


def _record_sample(
    *,
    case: dict,
    backend: str,
    pair: int,
    order_mode: str,
    sample_kind: str,
    is_warmup: bool,
    rec: dict,
    tsv_writer: csv.writer,
    tsv_file,
    jsonl_file,
    samples: list[dict],
) -> None:
    """Validate sample output, update record metadata, and flush+fsync incrementally."""
    stdout_text = rec.pop("stdout_text")
    stderr_text = rec.pop("stderr_text")
    ok, verdict, detail = checker.check_sample(
        case,
        backend,
        rec["exit_code"],
        stdout_text,
        stderr_text,
        timed_out=rec["timed_out"],
    )
    rec.update({
        "case_id": case["id"],
        "sample_kind": sample_kind,
        "is_warmup": is_warmup,
        "group": case["group"],
        "category": case["category"],
        "pair": pair,
        "order_mode": order_mode,
        "backend": backend,
        "ok": ok,
        "verdict": verdict,
        "detail": detail,
    })
    with _block_interrupt_signals():
        samples.append(rec)
        tsv_writer.writerow([
            rec["case_id"],
            sample_kind,
            is_warmup,
            rec["group"],
            rec["category"],
            pair,
            order_mode,
            backend,
            rec["cap_s"],
            rec["exit_code"],
            rec["timed_out"],
            rec["termination_signal"] or "",
            verdict,
            ok,
            f"{rec['wall_s']:.6f}",
            f"{rec['user_s']:.6f}",
            f"{rec['sys_s']:.6f}",
            f"{rec['cpu_s']:.6f}",
            rec["rss_kib"],
            rec["loadavg_1m_pre"],
            rec["stdout_sha256"],
            detail,
        ])
        tsv_file.flush()
        os.fsync(tsv_file.fileno())
        jsonl_file.write(json.dumps(rec) + "\n")
        jsonl_file.flush()
        os.fsync(jsonl_file.fileno())


def execute_manifest(
    *,
    manifest_path: Path,
    output_dir: Path,
    categories: list[str] | None = None,
    case_ids: list[str] | None = None,
    session_warmup_id: str | None = None,
    dry_run: bool = False,
    cwd: Path = Path("/repo"),
) -> int:
    """Verify binary and all executed inputs, then run per-case warmups and paired matrix."""
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    pins = manifest["pins"]
    bin_path = Path(pins["release_binary_container"])
    verify_input_file(bin_path, pins["release_binary_sha256"], None, "release binary")
    actual_bin_sha = pins["release_binary_sha256"]
    manifest_sha = sha256_file(manifest_path)

    default_affinity = manifest.get("cpu_affinity", pins.get("cpu_affinity", [0]))
    default_grace_s = float(manifest.get("kill_grace_s", pins.get("kill_grace_s", 5.0)))

    all_by_id = {c["id"]: c for c in manifest["cases"]}
    session_warmup_case = None
    if session_warmup_id is not None:
        if session_warmup_id not in all_by_id:
            raise SystemExit(f"Unknown session warmup case_id: {session_warmup_id}")
        session_warmup_case = all_by_id[session_warmup_id]
        verify_case_inputs(session_warmup_case, bin_path)

    selected = []
    for case in manifest["cases"]:
        if categories and case["category"] not in categories:
            continue
        if case_ids and case["id"] not in case_ids:
            continue
        verify_case_inputs(case, bin_path)
        selected.append(case)

    if dry_run:
        print(
            f"DRY-RUN OK: binary={bin_path} sha256={actual_bin_sha[:12]}.. "
            f"selected={len(selected)} cases warmup_policy={manifest.get('warmup_policy', 'per_case')}"
        )
        for c in selected[:10]:
            aux_n = len(c.get("auxiliary_inputs", []))
            print(
                f"  {c['id']} ({c['category']}) cap={c['cap_s']}s pairs={c['pairs']} "
                f"aux={aux_n} sched={c['order_schedule'][:4]}..."
            )
        return 0

    out_dir = output_dir.resolve()
    if out_dir.exists():
        raise SystemExit(f"Refusing to overwrite existing output directory: {out_dir}")
    out_dir.mkdir(parents=True)
    raw_dir = out_dir / "raw"
    raw_dir.mkdir()

    started_at = datetime.now(timezone.utc).isoformat()
    base_meta = {
        "protocol_version": manifest["protocol_version"],
        "manifest_path": str(manifest_path),
        "manifest_sha256": manifest_sha,
        "binary_path": str(bin_path),
        "binary_sha256": actual_bin_sha,
        "machine": platform.machine(),
        "scaling_governor": read_governor(),
        "cpu_affinity": default_affinity,
        "kill_grace_s": default_grace_s,
        "warmup_policy": manifest.get("warmup_policy", "per_case"),
        "session_warmup_id": session_warmup_id,
        "selected_case_ids": [c["id"] for c in selected],
        "started_at_utc": started_at,
    }
    atomic_write_json(out_dir / "run_metadata.json", base_meta)

    samples: list[dict] = []
    tsv_path = out_dir / "results.tsv"
    jsonl_path = out_dir / "results.jsonl"
    results_path = out_dir / "results.json"
    run_status = "interrupted"

    prev_sigterm = signal.getsignal(signal.SIGTERM)

    def _on_sigterm(_signum, _frame) -> None:
        raise KeyboardInterrupt("SIGTERM received")

    signal.signal(signal.SIGTERM, _on_sigterm)
    try:
        with tsv_path.open("w", newline="", encoding="utf-8") as tsv_f, jsonl_path.open("w", encoding="utf-8") as jsonl_f:
            writer = csv.writer(tsv_f, delimiter="\t", lineterminator="\n")
            writer.writerow(TSV_HEADER)
            tsv_f.flush()

            if session_warmup_case is not None:
                verify_case_inputs(session_warmup_case, bin_path)
                w_cap = float(session_warmup_case["cap_s"])
                w_grace = float(session_warmup_case.get("kill_grace_s", default_grace_s))
                w_aff = session_warmup_case.get("cpu_affinity", default_affinity)
                for backend in ("vm", "wam"):
                    rec = run_once(
                        session_warmup_case["commands"][backend],
                        cwd,
                        raw_dir,
                        f"session-warmup-{session_warmup_case['id']}-{backend}",
                        cap_s=w_cap,
                        kill_grace_s=w_grace,
                        cpu_affinity=w_aff,
                    )
                    _record_sample(
                        case=session_warmup_case,
                        backend=backend,
                        pair=0,
                        order_mode="session_warmup",
                        sample_kind="session_warmup",
                        is_warmup=True,
                        rec=rec,
                        tsv_writer=writer,
                        tsv_file=tsv_f,
                        jsonl_file=jsonl_f,
                        samples=samples,
                    )

            for case in selected:
                verify_case_inputs(case, bin_path)
                cid = case["id"]
                cap_s = float(case["cap_s"])
                grace_s = float(case.get("kill_grace_s", default_grace_s))
                affinity = case.get("cpu_affinity", default_affinity)

                # Per-case warmup (pair=0, excluded from final estimates)
                for backend in ("vm", "wam"):
                    w_tag = f"{cid}-p0-warmup-{backend}"
                    w_rec = run_once(
                        case["commands"][backend],
                        cwd,
                        raw_dir,
                        w_tag,
                        cap_s=cap_s,
                        kill_grace_s=grace_s,
                        cpu_affinity=affinity,
                    )
                    _record_sample(
                        case=case,
                        backend=backend,
                        pair=0,
                        order_mode="warmup",
                        sample_kind="warmup",
                        is_warmup=True,
                        rec=w_rec,
                        tsv_writer=writer,
                        tsv_file=tsv_f,
                        jsonl_file=jsonl_f,
                        samples=samples,
                    )
                    print(
                        f"{cid}\tp0(warmup)\t{backend}\t{w_rec['verdict']}\twall={w_rec['wall_s']:.4f}s\t"
                        f"cpu={w_rec['cpu_s']:.4f}s\trss={w_rec['rss_kib']}KiB\tload={w_rec['loadavg_1m_pre']}",
                        flush=True,
                    )

                for pair_idx, mode in enumerate(case["order_schedule"], start=1):
                    order = ("vm", "wam") if mode == "vm-first" else ("wam", "vm")
                    for backend in order:
                        tag = f"{cid}-p{pair_idx}-{backend}"
                        rec = run_once(
                            case["commands"][backend],
                            cwd,
                            raw_dir,
                            tag,
                            cap_s=cap_s,
                            kill_grace_s=grace_s,
                            cpu_affinity=affinity,
                        )
                        _record_sample(
                            case=case,
                            backend=backend,
                            pair=pair_idx,
                            order_mode=mode,
                            sample_kind="measured",
                            is_warmup=False,
                            rec=rec,
                            tsv_writer=writer,
                            tsv_file=tsv_f,
                            jsonl_file=jsonl_f,
                            samples=samples,
                        )
                        print(
                            f"{cid}\tp{pair_idx}\t{backend}\t{rec['verdict']}\twall={rec['wall_s']:.4f}s\t"
                            f"cpu={rec['cpu_s']:.4f}s\trss={rec['rss_kib']}KiB\tload={rec['loadavg_1m_pre']}",
                            flush=True,
                        )

                atomic_write_json(
                    results_path,
                    {
                        **base_meta,
                        "run_status": "in_progress",
                        "completed_samples": len(samples),
                        "samples": samples,
                    },
                )

        run_status = "completed"
    finally:
        with _block_interrupt_signals():
            try:
                atomic_write_json(
                    results_path,
                    {
                        **base_meta,
                        "run_status": run_status,
                        "completed_samples": len(samples),
                        "finished_at_utc": datetime.now(timezone.utc).isoformat(),
                        "samples": samples,
                    },
                )
            finally:
                signal.signal(signal.SIGTERM, prev_sigterm)
    return 0


def run_self_test() -> int:
    """Run focused runner self-tests: direct execution/affinity, wait4, ignored SIGTERM, wrong/malformed outputs, input corruption, incremental records."""
    results: list[tuple[str, bool, str]] = []

    def check(name: str, cond: bool, note: str) -> None:
        results.append((name, bool(cond), note))

    def _pid_running(pid: int) -> bool:
        try:
            wpid, _ = os.waitpid(pid, os.WNOHANG)
            if wpid == pid:
                return False
        except ChildProcessError:
            pass
        stat_path = Path(f"/proc/{pid}/stat")
        if stat_path.exists():
            fields = stat_path.read_text().rsplit(")", 1)[-1].split()
            if fields and fields[0] == "Z":
                return False
        try:
            os.kill(pid, 0)
            return True
        except ProcessLookupError:
            return False

    with tempfile.TemporaryDirectory(prefix="bench63_runner_selftest_") as td:
        tmp = Path(td)
        raw = tmp / "raw"
        raw.mkdir()

        # 1. Direct execution + CPU affinity + process group + wait4 accounting
        probe_script = tmp / "probe_bin.py"
        probe_script.write_text(
            "#!/usr/bin/env python3\n"
            "import json, os, sys\n"
            "args = sys.argv[1:]\n"
            "info = {\n"
            "  'pid': os.getpid(),\n"
            "  'pgid': os.getpgrp(),\n"
            "  'affinity': sorted(os.sched_getaffinity(0)),\n"
            "  'args': args,\n"
            "}\n"
            "if '--wam' in args:\n"
            "  print('[42]')\n"
            "else:\n"
            "  print('42')\n"
            "sys.stderr.write(json.dumps(info) + '\\n')\n",
            encoding="utf-8",
        )
        probe_script.chmod(0o755)
        rec = run_once(
            [sys.executable, str(probe_script), "input.metta"],
            tmp,
            raw,
            "direct_probe",
            cap_s=5.0,
            kill_grace_s=0.5,
            cpu_affinity=[0],
        )
        info = json.loads(rec["stderr_text"].strip())
        check("direct_exec_pgid_own_group", info["pgid"] == info["pid"], f"pid={info['pid']} pgid={info['pgid']}")
        check("direct_exec_cpu_affinity_0", info["affinity"] == [0], f"affinity={info['affinity']}")
        check("direct_exec_wait4_fields", rec["timed_out"] is False and rec["exit_code"] == 0 and rec["rss_kib"] > 0, f"rss={rec['rss_kib']}")

        # 2. Normal SIGTERM timeout + process group cleanup
        term_gc_file = tmp / "term_gc.pid"
        term_script = tmp / "term_timeout.py"
        term_script.write_text(
            "import os, subprocess, sys, time\n"
            f"p = subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(60)'])\n"
            f"open({str(term_gc_file)!r}, 'w').write(str(p.pid))\n"
            "time.sleep(60)\n",
            encoding="utf-8",
        )
        t_rec = run_once(
            [sys.executable, str(term_script)],
            tmp,
            raw,
            "term_timeout",
            cap_s=0.3,
            kill_grace_s=1.0,
            cpu_affinity=[0],
        )
        gc_pid = int(term_gc_file.read_text().strip())
        time.sleep(0.05)
        gc_alive = _pid_running(gc_pid)
        ok_t, verdict_t, _ = checker.check_sample(
            {"oracle_kind": "exact_scalar", "expected": {"values": ["42"]}},
            "vm",
            t_rec["exit_code"],
            t_rec["stdout_text"],
            t_rec["stderr_text"],
            timed_out=t_rec["timed_out"],
        )
        check(
            "timeout_sigterm_pgid",
            t_rec["timed_out"] is True and t_rec["termination_signal"] == "SIGTERM" and not gc_alive and not ok_t and verdict_t == "TIMEOUT",
            f"sig={t_rec['termination_signal']} rc={t_rec['exit_code']} gc_alive={gc_alive} verdict={verdict_t}",
        )

        # 3. Ignored SIGTERM escalates to SIGKILL across process group and classifies as TIMEOUT
        ign_gc_file = tmp / "ign_gc.pid"
        ign_script = tmp / "ign_sigterm.py"
        ign_script.write_text(
            "import signal, subprocess, sys, time\n"
            "signal.signal(signal.SIGTERM, signal.SIG_IGN)\n"
            "gc_code = 'import signal, time; signal.signal(signal.SIGTERM, signal.SIG_IGN); time.sleep(60)'\n"
            "p = subprocess.Popen([sys.executable, '-c', gc_code])\n"
            f"open({str(ign_gc_file)!r}, 'w').write(str(p.pid))\n"
            "time.sleep(60)\n",
            encoding="utf-8",
        )
        k_rec = run_once(
            [sys.executable, str(ign_script)],
            tmp,
            raw,
            "ignored_sigterm",
            cap_s=0.3,
            kill_grace_s=0.25,
            cpu_affinity=[0],
        )
        ign_gc_pid = int(ign_gc_file.read_text().strip())
        time.sleep(0.05)
        ign_gc_alive = _pid_running(ign_gc_pid)
        ok_k, verdict_k, _ = checker.check_sample(
            {"oracle_kind": "exact_scalar", "expected": {"values": ["42"]}},
            "wam",
            k_rec["exit_code"],
            k_rec["stdout_text"],
            k_rec["stderr_text"],
            timed_out=k_rec["timed_out"],
        )
        check(
            "ignored_sigterm_escalates_sigkill_timeout",
            k_rec["timed_out"] is True
            and k_rec["termination_signal"] == "SIGKILL"
            and k_rec["exit_code"] == -9
            and not ign_gc_alive
            and not ok_k
            and verdict_k == "TIMEOUT",
            f"sig={k_rec['termination_signal']} rc={k_rec['exit_code']} gc_alive={ign_gc_alive} verdict={verdict_k}",
        )

        # 4. Synthetic end-to-end manifest: per-case warmup, wrong answers, malformed output, input corruption, incremental records
        fake_bin = tmp / "fake_mork.py"
        fake_bin.write_text(
            "#!/usr/bin/env python3\n"
            "import sys\n"
            "args = sys.argv[1:]\n"
            "wam = '--wam' in args\n"
            "inp = [a for a in args if a != '--wam'][0]\n"
            "mode = open(inp).read().strip()\n"
            "if mode == 'ok':\n"
            "  print('[42]' if wam else '42')\n"
            "elif mode == 'wrong_wam':\n"
            "  print('[99]' if wam else '42')\n"
            "elif mode == 'malformed_wam':\n"
            "  print('[42, ]' if wam else '42')\n"
            "elif mode == 'mutate_next':\n"
            "  print('[42]' if wam else '42')\n"
            "  open(inp.replace('c_mutate', 'c_corrupt_midrun'), 'w').write('TAMPERED')\n",
            encoding="utf-8",
        )
        fake_bin.chmod(0o755)
        bin_sha = sha256_file(fake_bin)

        in_ok = tmp / "c_ok.metta"
        in_ok.write_text("ok\n", encoding="utf-8")
        helper = tmp / "helper.metta"
        helper.write_text("helper\n", encoding="utf-8")
        in_warm = tmp / "c_warm.metta"
        in_warm.write_text("ok\n", encoding="utf-8")
        in_wrong = tmp / "c_wrong.metta"
        in_wrong.write_text("wrong_wam\n", encoding="utf-8")
        in_mal = tmp / "c_mal.metta"
        in_mal.write_text("malformed_wam\n", encoding="utf-8")
        in_mut = tmp / "c_mutate.metta"
        in_mut.write_text("mutate_next\n", encoding="utf-8")
        in_mid = tmp / "c_corrupt_midrun.metta"
        in_mid.write_text("ok\n", encoding="utf-8")

        def mk_case(cid: str, p: Path, aux: list[dict] | None = None) -> dict:
            return {
                "id": cid,
                "group": "selftest",
                "category": "selftest",
                "host_path": str(p),
                "container_path": str(p),
                "sha256": sha256_file(p),
                "byte_len": p.stat().st_size,
                "auxiliary_inputs": aux or [],
                "oracle_kind": "exact_scalar",
                "expected": {"values": ["42"]},
                "cap_s": 5,
                "pairs": 1,
                "order_schedule": ["vm-first"],
                "commands": {"vm": [str(fake_bin), str(p)], "wam": [str(fake_bin), "--wam", str(p)]},
            }

        manifest_obj = {
            "protocol_version": "64-v2",
            "warmup_policy": "per_case",
            "cpu_affinity": [0],
            "kill_grace_s": 0.5,
            "pins": {"release_binary_container": str(fake_bin), "release_binary_sha256": bin_sha},
            "cases": [
                mk_case("c_warm", in_warm),
                mk_case(
                    "c_ok",
                    in_ok,
                    aux=[{
                        "role": "import_helper",
                        "container_path": str(helper),
                        "sha256": sha256_file(helper),
                        "byte_len": helper.stat().st_size,
                    }],
                ),
                mk_case("c_wrong", in_wrong),
                mk_case("c_mal", in_mal),
                mk_case("c_mutate", in_mut),
                mk_case("c_corrupt_midrun", in_mid),
            ],
        }
        mpath = tmp / "manifest.json"
        mpath.write_text(json.dumps(manifest_obj), encoding="utf-8")

        # 4a. Input corruption checks (primary, helper, warmup, binary)
        orig_helper = helper.read_text()
        helper.write_text("corrupted\n")
        try:
            execute_manifest(manifest_path=mpath, output_dir=tmp / "out_aux_bad", case_ids=["c_ok"], cwd=tmp)
            aux_rejected = False
        except SystemExit as exc:
            aux_rejected = "auxiliary" in str(exc)
        helper.write_text(orig_helper)
        check("reject_corrupted_helper_input", aux_rejected, "rejected corrupted helper input before exec")

        orig_warm = in_warm.read_text()
        in_warm.write_text("corrupted\n")
        try:
            execute_manifest(
                manifest_path=mpath,
                output_dir=tmp / "out_warm_bad",
                case_ids=["c_ok"],
                session_warmup_id="c_warm",
                cwd=tmp,
            )
            warm_rejected = False
        except SystemExit as exc:
            warm_rejected = "c_warm" in str(exc)
        in_warm.write_text(orig_warm)
        check("reject_corrupted_warmup_input", warm_rejected, "rejected corrupted warmup input even when filtered out")

        orig_ok = in_ok.read_text()
        in_ok.write_text("corrupted\n")
        try:
            execute_manifest(manifest_path=mpath, output_dir=tmp / "out_pri_bad", case_ids=["c_ok"], cwd=tmp)
            pri_rejected = False
        except SystemExit as exc:
            pri_rejected = "c_ok" in str(exc)
        in_ok.write_text(orig_ok)
        check("reject_corrupted_primary_input", pri_rejected, "rejected corrupted primary input")

        # 4b. Full run with per-case warmups, wrong answer, malformed output, and mid-run corruption preserving incremental records
        mid_out = tmp / "out_incremental"
        try:
            execute_manifest(
                manifest_path=mpath,
                output_dir=mid_out,
                case_ids=["c_ok", "c_wrong", "c_mal", "c_mutate", "c_corrupt_midrun"],
                cwd=tmp,
            )
            mid_aborted = False
        except SystemExit as exc:
            mid_aborted = "c_corrupt_midrun" in str(exc)

        jsonl_rows = [json.loads(line) for line in (mid_out / "results.jsonl").read_text().splitlines() if line.strip()]
        res_json = json.loads((mid_out / "results.json").read_text())
        tsv_lines = (mid_out / "results.tsv").read_text().splitlines()

        c_ok_warmups = [r for r in jsonl_rows if r["case_id"] == "c_ok" and r["is_warmup"]]
        c_wrong_measured = [r for r in jsonl_rows if r["case_id"] == "c_wrong" and not r["is_warmup"] and r["backend"] == "wam"]
        c_mal_measured = [r for r in jsonl_rows if r["case_id"] == "c_mal" and not r["is_warmup"] and r["backend"] == "wam"]

        check(
            "per_case_warmup_recorded",
            len(c_ok_warmups) == 2 and all(r["pair"] == 0 and r["sample_kind"] == "warmup" for r in c_ok_warmups),
            f"c_ok warmups={len(c_ok_warmups)}",
        )
        check(
            "runner_wrong_answer_rejected",
            len(c_wrong_measured) == 1 and c_wrong_measured[0]["verdict"] == "FAIL" and not c_wrong_measured[0]["ok"],
            f"wrong={c_wrong_measured}",
        )
        check(
            "runner_malformed_output_rejected",
            len(c_mal_measured) == 1 and c_mal_measured[0]["verdict"] == "FAIL" and not c_mal_measured[0]["ok"],
            f"mal={c_mal_measured}",
        )
        check(
            "incremental_records_preserved_on_abort",
            mid_aborted
            and len(jsonl_rows) == 16  # 4 completed cases * (2 warmup + 2 measured)
            and len(tsv_lines) == 17    # header + 16 rows
            and res_json["run_status"] == "interrupted"
            and len(res_json["samples"]) == 16,
            f"aborted={mid_aborted} jsonl={len(jsonl_rows)} json={len(res_json['samples'])} status={res_json['run_status']}",
        )

        # 5. Simulated spurious pidfd readiness must continue waiting until exit or actual deadline
        spurious_script = tmp / "spurious_sleep.py"
        spurious_script.write_text(
            "import sys, time\n"
            "time.sleep(float(sys.argv[1]))\n"
            "print('42')\n",
            encoding="utf-8",
        )
        orig_poll_cls = select.poll

        class _SpuriousPollFactory:
            def __init__(self, max_spurious: int | None) -> None:
                self.max_spurious = max_spurious
                self.calls = 0

            def __call__(self):
                real_poller = orig_poll_cls()
                factory = self

                class _WrappedPoller:
                    def __init__(self) -> None:
                        self._fd: int | None = None

                    def register(self, fd: int, eventmask: int = select.POLLIN) -> None:
                        self._fd = fd
                        real_poller.register(fd, eventmask)

                    def poll(self, timeout: int | None = None) -> list[tuple[int, int]]:
                        factory.calls += 1
                        if factory.max_spurious is None or factory.calls <= factory.max_spurious:
                            return [(self._fd if self._fd is not None else 0, select.POLLIN)]
                        return real_poller.poll(timeout)

                return _WrappedPoller()

        # 5a. Spurious readiness before normal completion must not falsely timeout
        sp_factory_a = _SpuriousPollFactory(max_spurious=3)
        select.poll = sp_factory_a
        try:
            sp_ok_rec = run_once(
                [sys.executable, str(spurious_script), "0.15"],
                tmp,
                raw,
                "spurious_pidfd_ok",
                cap_s=1.0,
                kill_grace_s=0.5,
                cpu_affinity=[0],
            )
        finally:
            select.poll = orig_poll_cls
        check(
            "spurious_pidfd_readiness_completes",
            sp_factory_a.calls >= 4
            and sp_ok_rec["timed_out"] is False
            and sp_ok_rec["termination_signal"] is None
            and sp_ok_rec["exit_code"] == 0
            and sp_ok_rec["stdout_text"].strip() == "42"
            and sp_ok_rec["wall_s"] >= 0.12,
            f"calls={sp_factory_a.calls} timed_out={sp_ok_rec['timed_out']} wall={sp_ok_rec['wall_s']}",
        )

        # 5b. Continuous spurious readiness must wait until actual deadline, never falsely timeout early
        sp_factory_b = _SpuriousPollFactory(max_spurious=None)
        select.poll = sp_factory_b
        try:
            sp_to_rec = run_once(
                [sys.executable, str(spurious_script), "60"],
                tmp,
                raw,
                "spurious_pidfd_deadline",
                cap_s=0.25,
                kill_grace_s=0.2,
                cpu_affinity=[0],
            )
        finally:
            select.poll = orig_poll_cls
        check(
            "spurious_pidfd_readiness_waits_deadline",
            sp_factory_b.calls >= 2
            and sp_to_rec["timed_out"] is True
            and sp_to_rec["termination_signal"] == "SIGTERM"
            and sp_to_rec["exit_code"] == -15
            and sp_to_rec["wall_s"] >= 0.22,
            f"calls={sp_factory_b.calls} wall={sp_to_rec['wall_s']} sig={sp_to_rec['termination_signal']}",
        )

        # 6. Runner SIGTERM during an active child ignoring SIGTERM terminates & reaps pgid promptly and persists interruption
        sig_child_pid_file = tmp / "sig_child.pid"
        sig_gc_pid_file = tmp / "sig_gc.pid"
        sig_bin = tmp / "sig_fake_bin.py"
        sig_bin.write_text(
            "#!/usr/bin/env python3\n"
            "import os, signal, subprocess, sys, time\n"
            "args = sys.argv[1:]\n"
            "wam = '--wam' in args\n"
            "inp = [a for a in args if a != '--wam'][0]\n"
            "mode = open(inp).read().strip()\n"
            "if mode == 'ok':\n"
            "  print('[42]' if wam else '42')\n"
            "elif mode == 'ignore_sigterm':\n"
            "  signal.signal(signal.SIGTERM, signal.SIG_IGN)\n"
            "  gc_code = (\n"
            "    'import os, signal, sys, time; '\n"
            "    'signal.signal(signal.SIGTERM, signal.SIG_IGN); '\n"
            "    'p = sys.argv[1]; '\n"
            "    'open(p + \".tmp\", \"w\").write(str(os.getpid())); '\n"
            "    'os.replace(p + \".tmp\", p); '\n"
            "    'time.sleep(60)'\n"
            "  )\n"
            f"  subprocess.Popen([sys.executable, '-c', gc_code, {str(sig_gc_pid_file)!r}])\n"
            f"  open({str(sig_child_pid_file)!r} + '.tmp', 'w').write(str(os.getpid()))\n"
            f"  os.replace({str(sig_child_pid_file)!r} + '.tmp', {str(sig_child_pid_file)!r})\n"
            "  time.sleep(60)\n",
            encoding="utf-8",
        )
        sig_bin.chmod(0o755)
        sig_bin_sha = sha256_file(sig_bin)

        in_sig_done = tmp / "sig_done.metta"
        in_sig_done.write_text("ok\n", encoding="utf-8")
        in_sig_hang = tmp / "sig_hang.metta"
        in_sig_hang.write_text("ignore_sigterm\n", encoding="utf-8")

        def mk_sig_case(cid: str, p: Path, cap_s: float) -> dict:
            return {
                "id": cid,
                "group": "selftest",
                "category": "selftest",
                "host_path": str(p),
                "container_path": str(p),
                "sha256": sha256_file(p),
                "byte_len": p.stat().st_size,
                "auxiliary_inputs": [],
                "oracle_kind": "exact_scalar",
                "expected": {"values": ["42"]},
                "cap_s": cap_s,
                "pairs": 1,
                "order_schedule": ["vm-first"],
                "commands": {"vm": [str(sig_bin), str(p)], "wam": [str(sig_bin), "--wam", str(p)]},
            }

        sig_manifest = tmp / "sig_manifest.json"
        sig_manifest.write_text(
            json.dumps({
                "protocol_version": "64-v2",
                "warmup_policy": "per_case",
                "cpu_affinity": [0],
                "kill_grace_s": 5.0,
                "pins": {"release_binary_container": str(sig_bin), "release_binary_sha256": sig_bin_sha},
                "cases": [
                    mk_sig_case("c_done", in_sig_done, 5.0),
                    mk_sig_case("c_hang", in_sig_hang, 30.0),
                ],
            }),
            encoding="utf-8",
        )
        sig_out = tmp / "out_sigterm"
        runner_proc = subprocess.Popen(
            [
                sys.executable,
                str(Path(__file__).resolve()),
                "--manifest",
                str(sig_manifest),
                "--output-dir",
                str(sig_out),
                "--cwd",
                str(tmp),
            ],
            cwd=tmp,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        )
        wait_deadline = time.monotonic() + 5.0
        while time.monotonic() < wait_deadline:
            if sig_child_pid_file.is_file() and sig_gc_pid_file.is_file():
                break
            if runner_proc.poll() is not None:
                break
            time.sleep(0.01)

        pids_ready = sig_child_pid_file.is_file() and sig_gc_pid_file.is_file()
        t_sig0 = time.monotonic()
        runner_proc.send_signal(signal.SIGTERM)
        try:
            runner_rc = runner_proc.wait(timeout=2.0)
            sig_elapsed = time.monotonic() - t_sig0
            runner_timed_out = False
        except subprocess.TimeoutExpired:
            runner_proc.kill()
            runner_rc = runner_proc.wait()
            sig_elapsed = time.monotonic() - t_sig0
            runner_timed_out = True
        finally:
            if runner_proc.stdout:
                runner_proc.stdout.close()
            if runner_proc.stderr:
                runner_proc.stderr.close()

        sig_child_alive = True
        sig_gc_alive = True
        if pids_ready:
            sig_child_pid = int(sig_child_pid_file.read_text().strip())
            sig_gc_pid = int(sig_gc_pid_file.read_text().strip())
            time.sleep(0.05)
            sig_child_alive = _pid_running(sig_child_pid)
            sig_gc_alive = _pid_running(sig_gc_pid)
            if sig_child_alive:
                _kill_pg_quiet(sig_child_pid, signal.SIGKILL)

        sig_res_path = sig_out / "results.json"
        sig_jsonl_path = sig_out / "results.jsonl"
        sig_tsv_path = sig_out / "results.tsv"
        sig_res = json.loads(sig_res_path.read_text()) if sig_res_path.is_file() else {}
        sig_jsonl_rows = (
            [json.loads(line) for line in sig_jsonl_path.read_text().splitlines() if line.strip()]
            if sig_jsonl_path.is_file()
            else []
        )
        sig_tsv_lines = sig_tsv_path.read_text().splitlines() if sig_tsv_path.is_file() else []
        stray_tmps = [p.name for p in sig_out.glob(".results.*.tmp.*")] if sig_out.exists() else []
        check(
            "runner_sigterm_during_ignored_child",
            pids_ready
            and not runner_timed_out
            and runner_rc != 0
            and sig_elapsed < 2.0
            and not sig_child_alive
            and not sig_gc_alive
            and sig_res.get("run_status") == "interrupted"
            and sig_res.get("completed_samples") == 4
            and len(sig_res.get("samples", [])) == 4
            and len(sig_jsonl_rows) == 4
            and len(sig_tsv_lines) == 5
            and not stray_tmps,
            f"ready={pids_ready} rc={runner_rc} elapsed={sig_elapsed:.3f}s child_alive={sig_child_alive} gc_alive={sig_gc_alive} status={sig_res.get('run_status')} samples={sig_res.get('completed_samples')} tmps={stray_tmps}",
        )

        # 7. Direct run_once KeyboardInterrupt during ignored-SIGTERM child+grandchild never hangs in Popen.__exit__
        ki_child_pid_file = tmp / "ki_child.pid"
        ki_gc_pid_file = tmp / "ki_gc.pid"
        ki_script = tmp / "ki_ignore_sigterm.py"
        ki_script.write_text(
            "import os, signal, subprocess, sys, time\n"
            "signal.signal(signal.SIGTERM, signal.SIG_IGN)\n"
            "gc_code = (\n"
            "  'import os, signal, sys, time; '\n"
            "  'signal.signal(signal.SIGTERM, signal.SIG_IGN); '\n"
            "  'p = sys.argv[1]; '\n"
            "  'open(p + \".tmp\", \"w\").write(str(os.getpid())); '\n"
            "  'os.replace(p + \".tmp\", p); '\n"
            "  'time.sleep(60)'\n"
            ")\n"
            f"subprocess.Popen([sys.executable, '-c', gc_code, {str(ki_gc_pid_file)!r}])\n"
            f"open({str(ki_child_pid_file)!r} + '.tmp', 'w').write(str(os.getpid()))\n"
            f"os.replace({str(ki_child_pid_file)!r} + '.tmp', {str(ki_child_pid_file)!r})\n"
            "time.sleep(60)\n",
            encoding="utf-8",
        )
        main_tid = threading.get_ident()
        stop_sender = threading.Event()
        sig_sent_at: list[float] = []

        def _send_sigint_when_ready() -> None:
            dl = time.monotonic() + 5.0
            while time.monotonic() < dl and not stop_sender.is_set():
                if ki_child_pid_file.is_file() and ki_gc_pid_file.is_file():
                    sig_sent_at.append(time.monotonic())
                    signal.pthread_kill(main_tid, signal.SIGINT)
                    return
                time.sleep(0.01)

        prev_sigint = signal.getsignal(signal.SIGINT)
        signal.signal(signal.SIGINT, signal.default_int_handler)
        sender = threading.Thread(target=_send_sigint_when_ready, daemon=True)
        ki_raised = False
        ki_elapsed = 999.0
        sender.start()
        try:
            run_once(
                [sys.executable, str(ki_script)],
                tmp,
                raw,
                "ki_ignored_sigterm",
                cap_s=30.0,
                kill_grace_s=5.0,
                cpu_affinity=[0],
            )
        except KeyboardInterrupt:
            ki_raised = True
            t_done = time.monotonic()
            ki_elapsed = (t_done - sig_sent_at[0]) if sig_sent_at else 999.0
        finally:
            stop_sender.set()
            sender.join(timeout=1.0)
            signal.signal(signal.SIGINT, prev_sigint)

        ki_child_alive = True
        ki_gc_alive = True
        if ki_child_pid_file.is_file() and ki_gc_pid_file.is_file():
            ki_child_pid = int(ki_child_pid_file.read_text().strip())
            ki_gc_pid = int(ki_gc_pid_file.read_text().strip())
            time.sleep(0.05)
            ki_child_alive = _pid_running(ki_child_pid)
            ki_gc_alive = _pid_running(ki_gc_pid)
            if ki_child_alive:
                _kill_pg_quiet(ki_child_pid, signal.SIGKILL)
        check(
            "run_once_keyboard_interrupt_kills_reaps_pg",
            ki_raised and ki_elapsed < 2.0 and not ki_child_alive and not ki_gc_alive,
            f"ki_raised={ki_raised} elapsed={ki_elapsed:.3f}s child_alive={ki_child_alive} gc_alive={ki_gc_alive}",
        )

    failed = [name for name, ok, _ in results if not ok]
    for name, ok, note in results:
        print(f"RUNNER SELF-TEST {name:<42} ok={ok} ({note})")
    if failed:
        print(f"RUNNER SELF-TEST FAILED: {failed}", file=sys.stderr)
        return 1
    print(f"ALL {len(results)} RUNNER SELF-TESTS PASSED")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description="Run frozen VM vs WAM paired matrix from manifest.json.")
    parser.add_argument("--self-test", action="store_true", help="Run built-in runner self-tests.")
    parser.add_argument("--manifest", type=Path)
    parser.add_argument("--output-dir", type=Path)
    parser.add_argument("--categories", nargs="+", default=None, help="Optional category filter")
    parser.add_argument("--case-ids", nargs="+", default=None, help="Optional explicit case id filter")
    parser.add_argument("--session-warmup-id", type=str, default=None, help="Optional additional session warmup case id")
    parser.add_argument("--cwd", type=Path, default=Path("/repo"), help="Working directory for executed commands (default: /repo)")
    parser.add_argument("--dry-run", action="store_true", help="Verify binary/input hashes and print schedule only")
    args = parser.parse_args()

    if args.self_test:
        return run_self_test()

    if not args.manifest or (not args.dry_run and not args.output_dir):
        parser.error("Provide --self-test OR --manifest (and --output-dir unless --dry-run)")

    try:
        return execute_manifest(
            manifest_path=args.manifest,
            output_dir=args.output_dir or Path("/dev/null"),
            categories=args.categories,
            case_ids=args.case_ids,
            session_warmup_id=args.session_warmup_id,
            dry_run=args.dry_run,
            cwd=args.cwd,
        )
    except KeyboardInterrupt as exc:
        print(f"Interrupted: {exc}", file=sys.stderr, flush=True)
        return 143 if "SIGTERM" in str(exc) else 130


if __name__ == "__main__":
    raise SystemExit(main())
