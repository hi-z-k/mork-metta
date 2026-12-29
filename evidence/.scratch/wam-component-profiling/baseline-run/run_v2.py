#!/usr/bin/env python3
"""Balanced, oracle-checked baseline runner for the three WAM/VM roles.

This is a corrected replacement for ``run.py`` in the same directory.  The
original runner is left untouched as evidence.  Differences that matter for
this collection:

* A **screening** phase runs every candidate once per role.  Only cases whose
  screen sample is an exact answer match on all three roles are measured.
* The strict oracle is materialised per role.  WAM prints a collapsed answer
  list as ``[<value>]``; the VM prints ``<value>``.  Only single-answer
  manifest cases are eligible, because a bare VM run prints the first answer
  while WAM prints all answers and those are not equivalent work.
* Measured blocks are the six role permutations, once per repetition, after one
  warmup per role.  Every role therefore appears once per position.
* Every process is captured with ``os.wait4`` (wall, user/sys CPU, peak RSS,
  faults, context switches), strict UTF-8 validation, structured failure
  status, timeout partial output, and pre/post load averages.
* Provenance records the pinned binary and input hashes, the parity image
  digest, CPU topology/governor, cgroup limits, affinity and exact argv.

The script is intended to run *inside* the parity container, mounted at
``/runner/run_v2.py``, with the frozen benchmark directory at ``/bench``, the
historical binary at ``/historical`` and a writable output directory at
``/out``.  It writes only below the output directory passed by the caller.
"""

import argparse
import hashlib
import itertools
import json
import os
import platform
import random
import shutil
import signal
import statistics
import subprocess
import sys
import threading
import time
from datetime import datetime, timezone
from pathlib import Path

SCHEMA = 3
ROLES = ('historical', 'current_wam', 'vm')
ROLE_LABELS = {
    'historical': 'historical WAM',
    'current_wam': 'current WAM',
    'vm': 'VM',
}

# Candidate cases were frozen by the earlier baseline-run/run.py.  Screening
# selects the subset that is exactly answer-compatible on all three roles.
CANDIDATE_CASES = (
    'fib_15',
    'fib_25',
    'foldallmatch_100_broad',
    'foldallmatch_1000_selective',
    'foldallspacecount_1000_broad',
    'peano_20',
    'permutations_4',
    'comp_c1_parse_2000_facts',
    'comp_c2_compile_50_a4',
    'comp_c3_direct_loop_5000',
    'comp_c5_space_mutate_1000',
    'comp_c6_repr_build_1000',
)

# Provenance constants from the frozen protocol and prior build records.  They
# are recorded, not re-derived here; binary hashes are checked at startup.
PINS = {
    'historical_app_revision': 'f1207fcd5150d234ca38ba09b9928198e29b96cd',
    'historical_scryer_revision': '47f2c4e7cf9232137e2d43c7190c5504eb1a0045',
    'current_app_revision': 'eec065fe5f473517fd6dd8c9466b2ebdcd11fac1',
    'wam_core_revision': '82d2901fbfd72a4cdb905237edfa822bfff82127',
    'mork_revision': '47694d1adf9ae5d7afc87a533b35b6f8f126e7b9',
}
EXPECTED_BINARY_SHA256 = {
    'historical': '4f05d0d7eb260c08445ace3401fd2b0ee99fdcd18a8c2d3d99f704ee98906b5f',
    'current_wam': '4d67e7a8b7d95d1c40c0403fc3cb7292bfbab3d8c3c94c6e2fd10f59ab8d2177',
    'vm': '4d67e7a8b7d95d1c40c0403fc3cb7292bfbab3d8c3c94c6e2fd10f59ab8d2177',
}
PARITY_IMAGE_ID = 'bd7e7bc9ead05606fc0b066684904e836f6b963ac2fce7ecb4bbb7a5b5e020b7'
PARITY_IMAGE_DIGEST = 'localhost/mork-parity@sha256:794a6fce4f471efeafdfa5a1408b145f628fa1d5ad00b84b1b9c7c7027d9487f'
QUIET_LOAD1_MAX = 2.0


def utc_now() -> str:
    return datetime.now(timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')


def utc_stamp() -> str:
    return datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with Path(path).open('rb') as f:
        for chunk in iter(lambda: f.read(1 << 20), b''):
            h.update(chunk)
    return h.hexdigest()


def decode_report(data: bytes) -> tuple[str, bool, int]:
    try:
        return data.decode('utf-8'), True, 0
    except UnicodeDecodeError:
        text = data.decode('utf-8', errors='replace')
        return text, False, text.count('\ufffd')


def read_text(path: str) -> str | None:
    try:
        return Path(path).read_text().strip()
    except OSError:
        return None


def role_argv() -> dict[str, list[str]]:
    return {
        'historical': ['/historical', '--wam'],
        'current_wam': ['/bench/bin/mork-metta', '--wam'],
        'vm': ['/bench/bin/mork-metta'],
    }


def cgroup_info() -> dict:
    info: dict[str, object] = {}
    for key, rel in (
        ('cpu_max', '/sys/fs/cgroup/cpu.max'),
        ('memory_max', '/sys/fs/cgroup/memory.max'),
        ('cpuset_effective', '/sys/fs/cgroup/cpuset.cpus.effective'),
        ('cgroup_self', '/proc/self/cgroup'),
    ):
        info[key] = read_text(rel)
    return info


def cpu_info() -> dict:
    model = None
    logical = None
    try:
        text = Path('/proc/cpuinfo').read_text()
        for line in text.splitlines():
            if line.startswith('model name') and model is None:
                model = line.split(':', 1)[1].strip()
            if line.startswith('processor'):
                logical = (logical or 0) + 1
    except OSError:
        pass
    return {
        'model': model,
        'logical_cpus': logical,
        'governor_cpu0': read_text('/sys/devices/system/cpu/cpu0/cpufreq/scaling_governor'),
    }


def redact_env(env: dict[str, str]) -> tuple[dict[str, str], str]:
    sensitive = ('token', 'secret', 'password', 'passwd', 'credential', 'api_key', 'apikey', 'auth')
    safe = {}
    for key in sorted(env):
        safe[key] = '<redacted>' if any(word in key.lower() for word in sensitive) else env[key]
    digest = sha256_bytes('\0'.join(f'{k}={env[k]}' for k in sorted(env)).encode())
    return safe, digest


def verify_binaries(binaries: dict[str, dict]) -> list[str]:
    problems = []
    for role, info in binaries.items():
        expected = EXPECTED_BINARY_SHA256[role]
        if info['sha256'] != expected:
            problems.append(f'{role}: expected {expected}, found {info["sha256"]}')
    return problems


def load_cases(manifest_path: Path, candidate_ids: tuple[str, ...]) -> dict[str, dict]:
    manifest = json.loads(manifest_path.read_text(encoding='utf-8'))
    by_id = {case['id']: case for case in manifest['cases']}
    missing = [case_id for case_id in candidate_ids if case_id not in by_id]
    if missing:
        raise SystemExit(f'manifest is missing candidate cases: {missing}')
    return {case_id: by_id[case_id] for case_id in candidate_ids}


def input_path(case: dict) -> Path:
    return Path('/bench/inputs') / Path(case['container_path']).name


def oracle_for(case: dict) -> dict:
    values = case['expected']['values']
    if len(values) != 1:
        raise ValueError(f'{case["id"]}: {len(values)} expected values; only single-answer cases are comparable')
    value = values[0]
    return {
        'values': values,
        'line': {
            'historical': f'[{value}]',
            'current_wam': f'[{value}]',
            'vm': value,
        },
        'rule': (
            'exact UTF-8 stdout, one optional trailing newline; '
            'WAM collapsed list [<value>] and bare VM <value>; rc == 0; stderr recorded but not scored'
        ),
    }


def exact_stdout_match(stdout_text: str, expected_line: str) -> bool:
    return stdout_text in (expected_line, expected_line + '\n')


def build_provenance(manifest_path: Path, cases: dict[str, dict], argv_by_role: dict[str, list[str]],
                     out_dir: Path, reps: int, affinity: str, image: str, run_id: str) -> dict:
    env = dict(os.environ)
    safe_env, env_digest = redact_env(env)
    binaries = {}
    for role, argv in argv_by_role.items():
        path = Path(argv[0])
        binaries[role] = {
            'path': str(path),
            'sha256': sha256_file(path) if path.exists() else None,
            'size_bytes': path.stat().st_size if path.exists() else None,
            'mtime_utc': datetime.fromtimestamp(path.stat().st_mtime, timezone.utc).strftime(
                '%Y-%m-%dT%H:%M:%SZ') if path.exists() else None,
        }
    try:
        available_cpus = sorted(os.sched_getaffinity(0))
    except AttributeError:
        available_cpus = []
    try:
        script_path = Path(sys.argv[0]).resolve()
        script = {'path': str(script_path), 'sha256': sha256_file(script_path)}
    except OSError:
        script = None
    return {
        'schema': SCHEMA,
        'created_at_utc': utc_now(),
        'run_id': run_id,
        'container_out_dir': str(out_dir),
        'pins': dict(PINS),
        'image': {
            'reference': image,
            'expected_image_id': PARITY_IMAGE_ID,
            'expected_digest_reference': PARITY_IMAGE_DIGEST,
        },
        'roles': {role: {'argv': argv} for role, argv in argv_by_role.items()},
        'binaries': binaries,
        'manifest': {'path': str(manifest_path), 'sha256': sha256_file(manifest_path)},
        'case_ids': list(cases),
        'case_inputs': {
            case_id: {
                'container_path': case['container_path'],
                'sha256': case['sha256'],
                'cap_s': case['cap_s'],
                'expected_values': case['expected']['values'],
            }
            for case_id, case in cases.items()
        },
        'roles_order': list(ROLES),
        'measured_repetitions': reps,
        'warmups_per_case_role': 1,
        'affinity': affinity,
        'available_cpus': available_cpus,
        'quiet_load1_max': QUIET_LOAD1_MAX,
        'platform': platform.uname()._asdict(),
        'cpu': cpu_info(),
        'cgroup': cgroup_info(),
        'python': {
            'version': sys.version,
            'executable': sys.executable,
            'implementation': platform.python_implementation(),
        },
        'environment_sha256': env_digest,
        'environment': safe_env,
        'script': script,
        'limitations': [
            'Historical and current integrations differ in storage, features and revisions; '
            'their difference is not a WAM-Core one-factor effect.',
            'Whole-process wall time includes startup, parse/load, evaluation and output.',
            'The historical build flags are not fully recorded in the original build log.',
            'Only single-answer manifest cases are eligible; multi-answer and first-answer-only paths differ.',
            'Host load is recorded per sample; the quiet rule is load1 < 2.0 but high-load samples are retained and flagged.',
            'This collection is exploratory: one warmup plus six balanced measured blocks per case.',
        ],
    }


def _drain_fd(fd: int, sink: list[bytes]) -> None:
    while True:
        try:
            chunk = os.read(fd, 1 << 16)
        except OSError:
            break
        if not chunk:
            break
        sink.append(chunk)


def _signal_group(pid: int, sig: int) -> None:
    try:
        os.killpg(pid, sig)
        return
    except (ProcessLookupError, PermissionError):
        pass
    try:
        os.kill(pid, sig)
    except ProcessLookupError:
        pass


def capture_process(argv: list[str], *, timeout_s: float, affinity: str,
                    term_grace_s: float = 0.5) -> dict:
    record: dict[str, object] = {
        'argv': list(argv),
        'cwd': os.getcwd(),
        'affinity': affinity,
        'affinity_applied': False,
        'timeout_cap_s': timeout_s,
        'started_at_utc': utc_now(),
        'loadavg_pre': list(os.getloadavg()),
        'load1_flagged': os.getloadavg()[0] >= QUIET_LOAD1_MAX,
        'wall_s': None,
        'returncode': None,
        'signal': None,
        'status': 'launch_error',
        'timed_out': False,
        'killed_with': None,
        'reap_timeout': False,
        'output_drain_timeout': False,
        'launch_error': None,
        'stdout_bytes': 0,
        'stderr_bytes': 0,
        'stdout_sha256': None,
        'stderr_sha256': None,
        'utf8_ok': False,
        'stdout_replacements': 0,
        'stderr_replacements': 0,
        'cpu_user_s': None,
        'cpu_system_s': None,
        'cpu_total_s': None,
        'cpu_percent_of_wall': None,
        'peak_rss_kb': None,
        'peak_rss_mib': None,
        'minor_faults': None,
        'major_faults': None,
        'voluntary_ctxt_switches': None,
        'involuntary_ctxt_switches': None,
        'stdout_text': '',
        'stderr_text': '',
        'stdout_lines': [],
    }

    def preexec() -> None:
        os.sched_setaffinity(0, {int(affinity)})

    popen_kwargs = {
        'stdout': subprocess.PIPE,
        'stderr': subprocess.PIPE,
        'start_new_session': True,
        'bufsize': 0,
    }
    if affinity not in ('none', '', None):
        popen_kwargs['preexec_fn'] = preexec

    start = time.monotonic()
    try:
        proc = subprocess.Popen(argv, **popen_kwargs)
        record['affinity_applied'] = affinity not in ('none', '', None)
    except BaseException as exc:
        record.update({
            'wall_s': time.monotonic() - start,
            'launch_error': f'{type(exc).__name__}: {exc}',
            'loadavg_post': list(os.getloadavg()),
        })
        return record

    out_chunks: list[bytes] = []
    err_chunks: list[bytes] = []
    readers = [
        threading.Thread(target=_drain_fd, args=(proc.stdout.fileno(), out_chunks), daemon=True),
        threading.Thread(target=_drain_fd, args=(proc.stderr.fileno(), err_chunks), daemon=True),
    ]
    for reader in readers:
        reader.start()

    status: int | None = None
    rusage = None
    deadline = start + timeout_s
    term_deadline = 0.0
    hard_deadline = 0.0
    while True:
        try:
            wpid, wstatus, wrusage = os.wait4(proc.pid, os.WNOHANG)
        except ChildProcessError:
            record['launch_error'] = 'ChildProcessError: process already reaped'
            break
        if wpid == proc.pid:
            status, rusage = wstatus, wrusage
            break
        now = time.monotonic()
        if not record['timed_out'] and now >= deadline:
            record['timed_out'] = True
            _signal_group(proc.pid, signal.SIGTERM)
            record['killed_with'] = 'SIGTERM'
            term_deadline = now + term_grace_s
            continue
        if record['timed_out'] and record['killed_with'] == 'SIGTERM' and now >= term_deadline:
            _signal_group(proc.pid, signal.SIGKILL)
            record['killed_with'] = 'SIGKILL'
            hard_deadline = now + 10.0
            continue
        if record['killed_with'] == 'SIGKILL' and now >= hard_deadline:
            record['reap_timeout'] = True
            break
        time.sleep(0.002)

    wall = time.monotonic() - start
    if status is not None:
        try:
            proc.returncode = os.waitstatus_to_exitcode(status)
        except (ValueError, OverflowError):
            proc.returncode = None
    for reader in readers:
        reader.join(timeout=5.0)
    if any(reader.is_alive() for reader in readers):
        record['output_drain_timeout'] = True
        for stream in (proc.stdout, proc.stderr):
            try:
                stream.close()
            except OSError:
                pass
        for reader in readers:
            reader.join(timeout=1.0)
    for stream in (proc.stdout, proc.stderr):
        try:
            stream.close()
        except OSError:
            pass

    stdout = b''.join(out_chunks)
    stderr = b''.join(err_chunks)
    stdout_text, stdout_utf8, stdout_repl = decode_report(stdout)
    stderr_text, stderr_utf8, stderr_repl = decode_report(stderr)
    rc = proc.returncode

    if rusage is not None:
        cpu_total = rusage.ru_utime + rusage.ru_stime
        record.update({
            'cpu_user_s': rusage.ru_utime,
            'cpu_system_s': rusage.ru_stime,
            'cpu_total_s': cpu_total,
            'cpu_percent_of_wall': (100.0 * cpu_total / wall) if wall > 0 else None,
            'peak_rss_kb': rusage.ru_maxrss,
            'peak_rss_mib': rusage.ru_maxrss / 1024.0,
            'minor_faults': rusage.ru_minflt,
            'major_faults': rusage.ru_majflt,
            'voluntary_ctxt_switches': rusage.ru_nvcsw,
            'involuntary_ctxt_switches': rusage.ru_nivcsw,
        })

    if record['timed_out']:
        status_name = 'timeout'
    elif record['launch_error'] is not None or rc is None:
        status_name = 'launch_error'
    elif rc != 0:
        status_name = 'nonzero_exit'
    elif not (stdout_utf8 and stderr_utf8):
        status_name = 'non_utf8'
    else:
        status_name = 'ok'

    record.update({
        'wall_s': wall,
        'returncode': rc,
        'signal': (-rc) if (rc is not None and rc < 0) else None,
        'status': status_name,
        'stdout_bytes': len(stdout),
        'stderr_bytes': len(stderr),
        'stdout_sha256': sha256_bytes(stdout),
        'stderr_sha256': sha256_bytes(stderr),
        'utf8_ok': stdout_utf8 and stderr_utf8,
        'stdout_replacements': stdout_repl,
        'stderr_replacements': stderr_repl,
        'stdout_text': stdout_text,
        'stderr_text': stderr_text,
        'stdout_lines': stdout_text.splitlines(),
        'loadavg_post': list(os.getloadavg()),
        'stdout_raw': stdout,
        'stderr_raw': stderr,
    })
    return record


def judge(case_id: str, role: str, oracle: dict, rec: dict) -> str:
    if rec['status'] != 'ok':
        return rec['status'].upper()
    expected = oracle['line'][role]
    if not exact_stdout_match(rec['stdout_text'], expected):
        return 'WRONG_ANSWER'
    return 'PASS'


def raw_paths(raw_dir: Path, stem: str) -> tuple[Path, Path]:
    return raw_dir / f'{stem}.stdout', raw_dir / f'{stem}.stderr'


def save_raw(raw_dir: Path, stem: str, rec: dict) -> tuple[str, str]:
    out, err = raw_paths(raw_dir, stem)
    out.write_bytes(rec.pop('stdout_raw'))
    err.write_bytes(rec.pop('stderr_raw'))
    return str(out), str(err)


def run_one(case_id: str, case: dict, role: str, phase: str, rep: int, order_index: int,
            oracle: dict, argv_by_role: dict[str, list[str]], raw_dir: Path) -> dict:
    argv = argv_by_role[role] + [str(input_path(case))]
    rec = capture_process(argv, timeout_s=float(case['cap_s']), affinity='0')
    verdict = judge(case_id, role, oracle, rec)
    stem = f'{phase}-{case_id}-r{rep}-o{order_index}-{role}'
    stdout_file, stderr_file = save_raw(raw_dir, stem, rec)
    rec.update({
        'case': case_id,
        'role': role,
        'phase': phase,
        'rep': rep,
        'order_index': order_index,
        'verdict': verdict,
        'expected_line': oracle['line'][role],
        'expected_line_sha256': sha256_bytes(oracle['line'][role].encode()),
        'oracle_rule': oracle['rule'],
        'input_path': str(input_path(case)),
        'input_sha256_expected': case['sha256'],
        'input_sha256_observed': sha256_file(input_path(case)),
        'stdout_path': stdout_file,
        'stderr_path': stderr_file,
        'load1_flagged': rec['loadavg_pre'][0] >= QUIET_LOAD1_MAX,
    })
    return rec


def write_json(path: Path, obj: dict) -> None:
    tmp = path.with_suffix(path.suffix + '.tmp')
    tmp.write_text(json.dumps(obj, indent=2, sort_keys=True) + '\n', encoding='utf-8')
    tmp.replace(path)


def write_jsonl(fh, obj: dict) -> None:
    fh.write(json.dumps(obj, sort_keys=True) + '\n')
    fh.flush()
    os.fsync(fh.fileno())


def screen(args, cases: dict[str, dict], oracle: dict[str, dict], argv_by_role: dict[str, list[str]],
           out_dir: Path) -> dict:
    screen_dir = out_dir / 'screen'
    raw_dir = screen_dir / 'raw'
    raw_dir.mkdir(parents=True, exist_ok=True)
    samples = []
    with (screen_dir / 'samples.jsonl').open('x', encoding='utf-8') as fh:
        for case_id, case in cases.items():
            for role in ROLES:
                rec = run_one(case_id, case, role, 'screen', 0, 0, oracle[case_id], argv_by_role, raw_dir)
                write_jsonl(fh, rec)
                samples.append(rec)
                print(f'screen {case_id} {role} {rec["verdict"]} {rec["wall_s"]:.3f}s', flush=True)
    summary = summarize_screen(samples, cases)
    write_json(screen_dir / 'summary.json', summary)
    return summary


def summarize_screen(samples: list[dict], cases: dict[str, dict]) -> dict:
    per_case = {}
    for case_id in cases:
        rows = [rec for rec in samples if rec['case'] == case_id]
        per_case[case_id] = {
            role: {
                'verdict': next((rec['verdict'] for rec in rows if rec['role'] == role), 'MISSING'),
                'status': next((rec['status'] for rec in rows if rec['role'] == role), None),
                'wall_s': next((rec['wall_s'] for rec in rows if rec['role'] == role), None),
                'stdout_sha256': next((rec['stdout_sha256'] for rec in rows if rec['role'] == role), None),
            }
            for role in ROLES
        }
    comparable = [
        case_id for case_id, roles in per_case.items()
        if all(roles[role]['verdict'] == 'PASS' for role in ROLES)
    ]
    excluded = {case_id: roles for case_id, roles in per_case.items() if case_id not in comparable}
    return {
        'created_at_utc': utc_now(),
        'criteria': 'all three roles PASS with exact oracle output; single expected value',
        'comparable_cases': comparable,
        'excluded_cases': excluded,
        'per_case': per_case,
    }


def bootstrap_ratio_ci(ratios: list[float], seed: int = 640632026, draws: int = 10000) -> dict:
    if not ratios:
        return {'median': None, 'ci95_low': None, 'ci95_high': None, 'n': 0}
    rng = random.Random(seed)
    medians = []
    n = len(ratios)
    for _ in range(draws):
        medians.append(statistics.median([ratios[rng.randrange(n)] for _ in range(n)]))
    medians.sort()
    return {
        'median': statistics.median(ratios),
        'ci95_low': medians[int(0.025 * draws)],
        'ci95_high': medians[int(0.975 * draws) - 1],
        'n': n,
        'method': 'percentile bootstrap over paired measured blocks',
    }


def measure(args, cases: dict[str, dict], comparable: list[str], oracle: dict[str, dict],
            argv_by_role: dict[str, list[str]], out_dir: Path) -> dict:
    measured_dir = out_dir / 'measured'
    raw_dir = measured_dir / 'raw'
    raw_dir.mkdir(parents=True, exist_ok=True)
    warmups = []
    measured = []
    permutations = list(itertools.permutations(ROLES))[:args.reps]
    if len(permutations) < args.reps:
        raise SystemExit('cannot request more measured repetitions than the six role permutations')
    with (measured_dir / 'samples.jsonl').open('x', encoding='utf-8') as fh:
        for case_id in comparable:
            case = cases[case_id]
            for role in ROLES:
                rec = run_one(case_id, case, role, 'warmup', -1, -1, oracle[case_id], argv_by_role, raw_dir)
                write_jsonl(fh, rec)
                warmups.append(rec)
                print(f'warmup {case_id} {role} {rec["verdict"]} {rec["wall_s"]:.3f}s', flush=True)
            for order_index, order in enumerate(permutations, 1):
                for role in order:
                    rec = run_one(case_id, case, role, 'measured', order_index, order_index,
                                  oracle[case_id], argv_by_role, raw_dir)
                    write_jsonl(fh, rec)
                    measured.append(rec)
                    print(f'measure {case_id} rep={order_index} {role} {rec["verdict"]} '
                          f'{rec["wall_s"]:.3f}s load1={rec["loadavg_pre"][0]:.2f}', flush=True)
    blocks = build_blocks(measured)
    with (measured_dir / 'blocks.jsonl').open('x', encoding='utf-8') as fh:
        for block in blocks:
            write_jsonl(fh, block)
    summary = summarize_measured(measured, warmups, blocks, comparable, cases)
    write_json(measured_dir / 'summary.json', summary)
    return summary


def build_blocks(measured: list[dict]) -> list[dict]:
    blocks = []
    for case_id in sorted({rec['case'] for rec in measured}):
        for rep in sorted({rec['rep'] for rec in measured if rec['case'] == case_id}):
            rows = [rec for rec in measured if rec['case'] == case_id and rec['rep'] == rep]
            blocks.append({
                'case': case_id,
                'rep': rep,
                'order': [rec['role'] for rec in sorted(rows, key=lambda r: r['order_index'])],
                'samples': {
                    rec['role']: {
                        'wall_s': rec['wall_s'],
                        'cpu_total_s': rec['cpu_total_s'],
                        'peak_rss_kb': rec['peak_rss_kb'],
                        'verdict': rec['verdict'],
                        'load1': rec['loadavg_pre'][0],
                        'stdout_sha256': rec['stdout_sha256'],
                    }
                    for rec in rows
                },
                'all_ok': all(rec['verdict'] == 'PASS' for rec in rows),
                'load1_flagged': any(rec['load1_flagged'] for rec in rows),
            })
    return blocks


def summarize_measured(measured: list[dict], warmups: list[dict], blocks: list[dict],
                       comparable: list[str], cases: dict[str, dict]) -> dict:
    per_case = {}
    for case_id in comparable:
        per_case[case_id] = {}
        case_blocks = [block for block in blocks if block['case'] == case_id and block['all_ok']]
        for role in ROLES:
            recs = [rec for rec in measured if rec['case'] == case_id and rec['role'] == role and rec['verdict'] == 'PASS']
            walls = [rec['wall_s'] for rec in recs]
            cpus = [rec['cpu_total_s'] for rec in recs if rec['cpu_total_s'] is not None]
            rss = [rec['peak_rss_kb'] for rec in recs if rec['peak_rss_kb'] is not None]
            per_case[case_id][role] = {
                'n_ok': len(recs),
                'n_total': len([rec for rec in measured if rec['case'] == case_id and rec['role'] == role]),
                'median_wall_s': statistics.median(walls) if walls else None,
                'min_wall_s': min(walls) if walls else None,
                'max_wall_s': max(walls) if walls else None,
                'median_cpu_s': statistics.median(cpus) if cpus else None,
                'max_rss_kb': max(rss) if rss else None,
                'stdout_sha256_set': sorted({rec['stdout_sha256'] for rec in recs}),
            }
        pairs = {}
        for numerator, denominator, label in (
            ('historical', 'vm', 'historical_over_vm'),
            ('current_wam', 'vm', 'current_over_vm'),
            ('current_wam', 'historical', 'current_over_historical'),
        ):
            ratios = []
            for block in case_blocks:
                a = block['samples'].get(numerator, {})
                b = block['samples'].get(denominator, {})
                if a.get('verdict') == 'PASS' and b.get('verdict') == 'PASS' and a.get('wall_s') and b.get('wall_s'):
                    ratios.append(a['wall_s'] / b['wall_s'])
            pairs[label] = bootstrap_ratio_ci(ratios)
        per_case[case_id]['paired_ratios'] = pairs
    all_measured = [rec for rec in measured]
    status_counts = {}
    for rec in all_measured:
        status_counts[rec['verdict']] = status_counts.get(rec['verdict'], 0) + 1
    flagged = [rec for rec in all_measured if rec['load1_flagged']]
    loads = [rec['loadavg_pre'][0] for rec in all_measured]
    return {
        'created_at_utc': utc_now(),
        'measured_cases': comparable,
        'repetitions': len({rec['rep'] for rec in measured}),
        'samples_total': len(all_measured),
        'status_counts': status_counts,
        'warmup_status_counts': {
            verdict: sum(1 for rec in warmups if rec['verdict'] == verdict)
            for verdict in sorted({rec['verdict'] for rec in warmups})
        },
        'blocks_total': len(blocks),
        'blocks_all_ok': sum(1 for block in blocks if block['all_ok']),
        'load': {
            'pre_run_load1_min': min(loads) if loads else None,
            'pre_run_load1_median': statistics.median(loads) if loads else None,
            'pre_run_load1_max': max(loads) if loads else None,
            'flagged_samples': len(flagged),
            'total_samples': len(all_measured),
            'quiet_rule': f'load1 < {QUIET_LOAD1_MAX}',
        },
        'per_case': per_case,
        'limitations': [
            'Six balanced measured blocks per case; ratios are descriptive, not confirmatory.',
            'Wall time is whole-process and includes startup and output; it is not an eval-only cost.',
            'Role ratios compare complete integrations and cannot isolate WAM-Core.',
            'Flagged high-load samples are retained; the report must state how many were flagged.',
            'Instruction-count shares from Callgrind are not native wall-time shares and are not used here.',
        ],
    }


def selftest(out_dir: Path) -> int:
    scripts = out_dir / 'selftest-scripts'
    scripts.mkdir(parents=True, exist_ok=True)
    (scripts / 'ok.py').write_text("import sys\nsys.stdout.write('[610]\\n')\n")
    (scripts / 'wrong.py').write_text("import sys\nsys.stdout.write('[611]\\n')\n")
    (scripts / 'fail.py').write_text("import sys\nsys.stdout.write('partial\\n')\nsys.exit(7)\n")
    (scripts / 'nonutf8.py').write_text("import sys\nsys.stdout.buffer.write(b'\\xff[610]\\n')\n")
    (scripts / 'selfkill.py').write_text("import os,signal\nos.kill(os.getpid(), signal.SIGKILL)\n")
    (scripts / 'slow.py').write_text("import sys,time\nsys.stdout.write('partial\\n')\nsys.stdout.flush()\ntime.sleep(30)\n")
    checks = []
    oracle = {'line': {'historical': '[610]', 'current_wam': '[610]', 'vm': '610'}, 'rule': 'test'}
    for name, script, role, cap, expected in (
        ('ok', 'ok.py', 'historical', 5.0, 'PASS'),
        ('wrong', 'wrong.py', 'historical', 5.0, 'WRONG_ANSWER'),
        ('nonzero', 'fail.py', 'historical', 5.0, 'NONZERO_EXIT'),
        ('non_utf8', 'nonutf8.py', 'historical', 5.0, 'NON_UTF8'),
        ('signal', 'selfkill.py', 'historical', 5.0, 'NONZERO_EXIT'),
        ('timeout', 'slow.py', 'historical', 1.0, 'TIMEOUT'),
    ):
        rec = capture_process([sys.executable, str(scripts / script)], timeout_s=cap, affinity='none')
        verdict = judge('selftest', role, oracle, rec)
        checks.append({'name': name, 'status': rec['status'], 'verdict': verdict, 'ok': verdict == expected})
        print(f'selftest {name}: status={rec["status"]} verdict={verdict} expected={expected}', flush=True)
    result = {'checks': checks, 'all_ok': all(check['ok'] for check in checks)}
    write_json(out_dir / 'selftest.json', result)
    return 0 if result['all_ok'] else 1


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument('--manifest', default='/bench/manifest.json')
    parser.add_argument('--out', required=True)
    parser.add_argument('--mode', choices=('screen', 'measure', 'both', 'selftest'), default='both')
    parser.add_argument('--cases', default=','.join(CANDIDATE_CASES))
    parser.add_argument('--reps', type=int, default=6)
    parser.add_argument('--image', default=PARITY_IMAGE_DIGEST)
    parser.add_argument('--run-id', default=None,
                        help='host run identifier; defaults to the output directory name')
    args = parser.parse_args()

    out_dir = Path(args.out)
    out_dir.mkdir(parents=True, exist_ok=True)
    run_id = args.run_id or (out_dir.name if out_dir.name not in ('', 'out') else utc_stamp())

    if args.mode == 'selftest':
        return selftest(out_dir)

    manifest_path = Path(args.manifest)
    candidate_ids = tuple(case_id.strip() for case_id in args.cases.split(',') if case_id.strip())
    cases = load_cases(manifest_path, candidate_ids)
    oracle = {case_id: oracle_for(case) for case_id, case in cases.items()}

    # Hash verification is mandatory and happens before any timing sample.
    observed_hashes = {}
    for role, argv in role_argv().items():
        path = Path(argv[0])
        if not path.exists():
            raise SystemExit(f'missing {role} binary: {path}')
        observed_hashes[role] = sha256_file(path)
    problems = verify_binaries({role: {'sha256': digest} for role, digest in observed_hashes.items()})
    if problems:
        raise SystemExit('binary provenance mismatch: ' + '; '.join(problems))
    for case_id, case in cases.items():
        observed = sha256_file(input_path(case))
        if observed != case['sha256']:
            raise SystemExit(f'{case_id}: input hash mismatch: expected {case["sha256"]}, found {observed}')

    argv_by_role = role_argv()
    provenance = build_provenance(manifest_path, cases, argv_by_role, out_dir, args.reps, '0',
                                  args.image, run_id)
    provenance['observed_binary_sha256'] = observed_hashes
    provenance['oracle'] = oracle
    write_json(out_dir / 'provenance.json', provenance)
    write_json(out_dir / 'oracle.json', oracle)

    if args.mode in ('screen', 'both'):
        screen_summary = screen(args, cases, oracle, argv_by_role, out_dir)
    else:
        screen_path = out_dir / 'screen' / 'summary.json'
        if not screen_path.exists():
            raise SystemExit('measure mode requires screen/summary.json; run --mode both')
        screen_summary = json.loads(screen_path.read_text(encoding='utf-8'))

    comparable = screen_summary['comparable_cases']
    if not comparable:
        raise SystemExit('no case passed the three-role screen; nothing to measure')

    if args.mode in ('measure', 'both'):
        measured_summary = measure(args, cases, comparable, oracle, argv_by_role, out_dir)
    else:
        measured_summary = None

    final = {
        'run_id': run_id,
        'container_out_dir': str(out_dir),
        'completed_at_utc': utc_now(),
        'screen': screen_summary,
        'measured': measured_summary,
    }
    write_json(out_dir / 'summary.json', final)
    print(f'comparable cases: {", ".join(comparable)}', flush=True)
    if measured_summary is not None:
        print(f'measured blocks all ok: {measured_summary["blocks_all_ok"]}/{measured_summary["blocks_total"]}', flush=True)
        print(f'status counts: {measured_summary["status_counts"]}', flush=True)
        print(f'flagged samples: {measured_summary["load"]["flagged_samples"]}/{measured_summary["load"]["total_samples"]}', flush=True)
    return 0 if measured_summary is None or measured_summary['blocks_all_ok'] == measured_summary['blocks_total'] else 2


if __name__ == '__main__':
    sys.exit(main())
