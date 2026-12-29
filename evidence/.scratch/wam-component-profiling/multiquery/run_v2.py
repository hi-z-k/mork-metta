#!/usr/bin/env python3
"""Versioned multi-answer benchmark harness (schema v2).

This replaces the reviewed `run.py` without modifying it.  Differences:

* every sample is a structured record, including timeouts, non-UTF-8 output,
  non-zero exits, signals, and launch failures, with partial raw output kept;
* per-process user/system CPU and peak RSS come from ``os.wait4`` (rusage);
* exact argv, timeout cap, affinity, environment, binaries, inputs and cgroup
  limits are recorded as provenance;
* the strict duplicate/order oracle is retained and materialised so it can be
  audited independently of the runner;
* ``--selftest`` exercises the runner with bounded fake processes.

Run the real matrix inside the parity container (the current binary needs the
container's libpython), e.g.::

    podman run --rm --cpuset-cpus=0 \
      -v "$PWD:/project:ro" -v "$PWD/.scratch/wam-component-profiling/multiquery/artifacts-v2:/out:rw" \
      localhost/mork-parity@sha256:794a... \
      python3 /project/.scratch/wam-component-profiling/multiquery/run_v2.py \
        --root /project --out /out --image localhost/mork-parity@sha256:794a...

Run the synthetic harness check on the host first::

    python3 .scratch/wam-component-profiling/multiquery/run_v2.py --selftest
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import platform
import re
import shutil
import signal
import statistics
import subprocess
import sys
import tempfile
import threading
import time
from datetime import datetime, timezone
from pathlib import Path

SCHEMA = 2

# Ten collapse-over-superpose queries.  ``superpose`` deliberately repeats
# ``i+1`` so a backend that deduplicates or reorders answers fails the oracle.
N_CASES = 10
CASES = [f'!(collapse (superpose ({i} {i + 1} {i + 1} {i + 2})))' for i in range(N_CASES)]
CASE_ANSWERS = [f'({i} {i + 1} {i + 1} {i + 2})' for i in range(N_CASES)]

ROLE_ORDER = ('historical_wam', 'current_wam', 'vm')
SENSITIVE_ENV = re.compile(r'(?i)(token|secret|password|passwd|credential|api[_-]?key|auth)')



def utc_now() -> str:
    return datetime.now(timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')


def run_id() -> str:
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
    """Return (text, strict_utf8_ok, replacement_char_count)."""
    try:
        return data.decode('utf-8'), True, 0
    except UnicodeDecodeError:
        text = data.decode('utf-8', errors='replace')
        return text, False, text.count('\ufffd')


def read_text(path: Path) -> str | None:
    try:
        return Path(path).read_text().strip()
    except OSError:
        return None


def role_argv(root: Path) -> dict[str, list[str]]:
    return {
        'historical_wam': [
            str(root / '.scratch/wam-timeout-fixes/implementation-pass/logs/history-a-binary'),
            '--wam',
        ],
        'current_wam': [str(root / '.scratch/wam-core/benchmark-63/bin/mork-metta'), '--wam'],
        'vm': [str(root / '.scratch/wam-core/benchmark-63/bin/mork-metta')],
    }


def expected_for(role: str, case_indices: list[int]) -> list[str]:
    """Strict oracle: exact lines, duplicates and order preserved.

    Historical/current WAM print a collapsed answer list as ``[<expr>]``.  The
    VM prints the same collapsed list as ``<expr>`` (no brackets).  Both forms
    keep the multiplicity and order supplied to ``superpose``.
    """
    answers = [CASE_ANSWERS[i] for i in case_indices]
    if role == 'vm':
        return answers
    return [f'[{answer}]' for answer in answers]


def materialise_oracle() -> dict:
    return {
        'schema': SCHEMA,
        'kind': 'strict-duplicate-order',
        'description': (
            'collapse(superpose(...)) must preserve duplicate multiplicity and '
            'input order. WAM prints [<list>]; VM prints <list>.'
        ),
        'cases': [
            {
                'id': f'case_{i:02d}',
                'query': CASES[i],
                'answer': CASE_ANSWERS[i],
                'expected': {role: expected_for(role, [i]) for role in ROLE_ORDER},
            }
            for i in range(N_CASES)
        ],
        'batch': {
            'id': 'batch_all',
            'queries': CASES,
            'expected': {role: expected_for(role, list(range(N_CASES))) for role in ROLE_ORDER},
        },
    }


def redact_env(env: dict[str, str]) -> tuple[dict[str, str], str]:
    safe: dict[str, str] = {}
    for key in sorted(env):
        value = env[key]
        safe[key] = '<redacted>' if SENSITIVE_ENV.search(key) else value
    digest = sha256_bytes('\0'.join(f'{k}={env[k]}' for k in sorted(env)).encode())
    return safe, digest


def cgroup_info() -> dict:
    info: dict[str, object] = {}
    for key, rel in (
        ('cpu_max', '/sys/fs/cgroup/cpu.max'),
        ('memory_max', '/sys/fs/cgroup/memory.max'),
        ('cpuset_effective', '/sys/fs/cgroup/cpuset.cpus.effective'),
        ('cgroup_self', '/proc/self/cgroup'),
    ):
        info[key] = read_text(Path(rel))
    if info.get('cpu_max') is None:
        info['cpu_max'] = read_text(Path('/sys/fs/cgroup/cpu/cpu.cfs_quota_us'))
    return info


def provenance(root: Path, out_dir: Path, image: str | None, roles: dict[str, list[str]],
               inputs: dict[str, Path], cap: float, affinity: str,
               oracle_obj: dict | None = None) -> dict:
    env = dict(os.environ)
    safe_env, env_digest = redact_env(env)
    binaries = {}
    for role, argv in roles.items():
        path = Path(argv[0])
        binaries[role] = {
            'path': str(path),
            'sha256': sha256_file(path) if path.exists() else None,
            'size_bytes': path.stat().st_size if path.exists() else None,
            'mtime_utc': datetime.fromtimestamp(path.stat().st_mtime, timezone.utc).strftime(
                '%Y-%m-%dT%H:%M:%SZ') if path.exists() else None,
        }
    try:
        affinity_list = sorted(os.sched_getaffinity(0))
    except AttributeError:
        affinity_list = []
    return {
        'schema': SCHEMA,
        'created_at_utc': utc_now(),
        'root': str(root),
        'out_dir': str(out_dir),
        'image': image,
        'roles': {role: {'argv': argv} for role, argv in roles.items()},
        'binaries': binaries,
        'inputs': {name: {'path': str(p), 'sha256': sha256_file(p)} for name, p in inputs.items()},
        'timeout_cap_s': cap,
        'affinity': affinity,
        'available_cpus': affinity_list,
        'taskset': shutil.which('taskset'),
        'python': {
            'version': sys.version,
            'executable': sys.executable,
            'implementation': platform.python_implementation(),
        },
        'platform': platform.uname()._asdict(),
        'cgroup': cgroup_info(),
        'environment': safe_env,
        'environment_sha256': env_digest,
        'cwd': os.getcwd(),
        'pid': os.getpid(),
        'argv': sys.argv,
        'script': ({
            'path': str(Path(sys.argv[0]).resolve()),
            'sha256': sha256_file(Path(sys.argv[0]).resolve()),
        } if Path(sys.argv[0]).exists() else None),
        'oracle_sha256': sha256_bytes(json.dumps(
            oracle_obj if oracle_obj is not None else materialise_oracle(),
            sort_keys=True).encode()),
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
    except ProcessLookupError:
        return
    except PermissionError:
        pass
    try:
        os.kill(pid, sig)
    except ProcessLookupError:
        pass


def capture_process(argv: list[str], *, timeout_s: float, cwd: str | None = None,
                    env: dict[str, str] | None = None, affinity: str = 'none',
                    term_grace_s: float = 0.5) -> dict:
    """Run ``argv`` capturing exit status, rusage and output.

    Uses ``os.wait4`` directly so ``ru_utime``/``ru_stime``/``ru_maxrss`` are
    available.  The process is started in a new session so the whole group can
    be terminated on timeout.  Partial output written before a kill is kept.
    """
    exec_argv = list(argv)
    affinity_applied = False
    if affinity not in ('none', '', None):
        taskset = shutil.which('taskset')
        if taskset:
            exec_argv = [taskset, '-c', str(affinity)] + exec_argv
            affinity_applied = True

    record: dict[str, object] = {
        'argv_requested': list(argv),
        'argv': exec_argv,
        'cwd': cwd,
        'affinity': affinity,
        'affinity_applied': affinity_applied,
        'timeout_cap_s': timeout_s,
        'started_at_utc': utc_now(),
        'loadavg_1m_pre': list(os.getloadavg()),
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
    }

    start = time.monotonic()
    try:
        proc = subprocess.Popen(
            exec_argv,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            cwd=cwd,
            env=env,
            start_new_session=True,
            bufsize=0,
        )
    except BaseException as exc:  # launch failure is data, not a crash
        record.update({
            'wall_s': time.monotonic() - start,
            'status': 'launch_error',
            'launch_error': f'{type(exc).__name__}: {exc}',
            'stdout_text': '',
            'stderr_text': '',
            'stdout_lines': [],
            'stdout_raw': b'',
            'stderr_raw': b'',
            'loadavg_1m_post': list(os.getloadavg()),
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
    _stderr_text, stderr_utf8, stderr_repl = decode_report(stderr)

    rc = proc.returncode
    if rusage is not None:
        cpu_user = rusage.ru_utime
        cpu_system = rusage.ru_stime
        cpu_total = cpu_user + cpu_system
        peak_kb = rusage.ru_maxrss
        record.update({
            'cpu_user_s': cpu_user,
            'cpu_system_s': cpu_system,
            'cpu_total_s': cpu_total,
            'cpu_percent_of_wall': (100.0 * cpu_total / wall) if wall > 0 else None,
            'peak_rss_kb': peak_kb,
            'peak_rss_mib': peak_kb / 1024.0,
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
        'stderr_text': _stderr_text,
        'stdout_lines': stdout_text.splitlines(),
        'stdout_raw': stdout,
        'stderr_raw': stderr,
        'loadavg_1m_post': list(os.getloadavg()),
    })
    return record


def run_selftest(out_root: Path) -> int:
    """Bounded synthetic checks for timeout/non-UTF-8/failure handling."""
    selftest_dir = out_root / f'selftest-{run_id()}'
    selftest_dir.mkdir(parents=True, exist_ok=False)
    scripts = selftest_dir / 'scripts'
    scripts.mkdir()

    (scripts / 'ok.py').write_text("import sys\nsys.stdout.write('[(1 2 2 3)]\\n')\n")
    (scripts / 'wrong.py').write_text("import sys\nsys.stdout.write('[(1 2 3)]\\n')\n")
    (scripts / 'slow.py').write_text(
        "import sys,time\n"
        "sys.stdout.write('partial-before-timeout\\n')\n"
        "sys.stdout.flush()\n"
        "time.sleep(30)\n"
    )
    (scripts / 'fail.py').write_text(
        "import sys\nsys.stdout.write('partial-before-exit\\n')\nsys.stdout.flush()\nsys.exit(7)\n"
    )
    (scripts / 'nonutf8.py').write_text(
        "import sys\nsys.stdout.buffer.write(b'\\xff\\xfe[(1 2 2 3)]\\n')\nsys.stdout.buffer.flush()\n"
    )
    (scripts / 'selfkill.py').write_text("import os,signal\nos.kill(os.getpid(), signal.SIGKILL)\n")

    cases = [
        {
            'name': 'ok',
            'argv': [sys.executable, str(scripts / 'ok.py')],
            'expected': ['[(1 2 2 3)]'],
            'cap': 5.0,
            'expect': {'status': 'ok', 'oracle_ok': True, 'utf8_ok': True},
        },
        {
            'name': 'wrong_answer',
            'argv': [sys.executable, str(scripts / 'wrong.py')],
            'expected': ['[(1 2 2 3)]'],
            'cap': 5.0,
            'expect': {'status': 'wrong_answer', 'oracle_ok': False},
        },
        {
            'name': 'timeout_partial',
            'argv': [sys.executable, str(scripts / 'slow.py')],
            'expected': [],
            'cap': 0.4,
            'expect': {'status': 'timeout', 'timed_out': True,
                       'stdout_contains': 'partial-before-timeout'},
        },
        {
            'name': 'nonzero_with_partial',
            'argv': [sys.executable, str(scripts / 'fail.py')],
            'expected': [],
            'cap': 5.0,
            'expect': {'status': 'nonzero_exit', 'returncode': 7,
                       'stdout_contains': 'partial-before-exit'},
        },
        {
            'name': 'non_utf8',
            'argv': [sys.executable, str(scripts / 'nonutf8.py')],
            'expected': ['[(1 2 2 3)]'],
            'cap': 5.0,
            'expect': {'status': 'non_utf8', 'utf8_ok': False, 'oracle_ok': False,
                       'stdout_bytes_min': 1},
        },
        {
            'name': 'launch_error',
            'argv': [str(selftest_dir / 'does-not-exist'), 'x'],
            'expected': [],
            'cap': 5.0,
            'expect': {'status': 'launch_error', 'launch_error_present': True,
                       'stdout_lines_empty': True},
        },
        {
            'name': 'signal_death',
            'argv': [sys.executable, str(scripts / 'selfkill.py')],
            'expected': [],
            'cap': 5.0,
            'expect': {'status': 'nonzero_exit', 'signal': signal.SIGKILL,
                       'returncode': -signal.SIGKILL},
        },
    ]

    checks = []
    records = []
    started = time.monotonic()
    for case in cases:
        rec = capture_process(case['argv'], timeout_s=case['cap'])
        stdout_text = rec.pop('stdout_text', '')
        stderr_text = rec.pop('stderr_text', '')
        stdout_raw = rec.pop('stdout_raw', b'')
        stderr_raw = rec.pop('stderr_raw', b'')
        raw_base = selftest_dir / case['name']
        raw_base.with_suffix('.stdout').write_bytes(stdout_raw)
        raw_base.with_suffix('.stderr').write_bytes(stderr_raw)
        oracle_ok = (
            rec['returncode'] == 0 and rec['utf8_ok']
            and rec['stdout_lines'] == case['expected']
        )
        rec['oracle_ok'] = oracle_ok
        if rec['status'] == 'ok' and not oracle_ok:
            rec['status'] = 'wrong_answer'
        rec['name'] = case['name']
        rec['expect'] = case['expect']
        records.append(rec)

        exp = case['expect']
        case_checks = []
        def check(key: str, ok: bool) -> None:
            case_checks.append({'check': key, 'ok': bool(ok)})
        for key in ('status', 'oracle_ok', 'utf8_ok', 'timed_out', 'returncode', 'signal',
                    'stdout_bytes'):
            if key in exp:
                check(key, rec[key] == exp[key])
        if 'stdout_bytes_min' in exp:
            check('stdout_bytes_min', (rec['stdout_bytes'] or 0) >= exp['stdout_bytes_min'])
        if 'stdout_contains' in exp:
            check('stdout_contains', exp['stdout_contains'] in stdout_text)
        if exp.get('launch_error_present'):
            check('launch_error_present', bool(rec['launch_error']))
        if exp.get('stdout_lines_empty'):
            check('stdout_lines_empty', rec['stdout_lines'] == [])
        if case['name'] == 'timeout_partial':
            check('timeout_is_bounded', rec['wall_s'] < case['cap'] + 5.0)
            check('timeout_has_rusage', rec['cpu_user_s'] is not None)
        checks.append({'name': case['name'], 'ok': all(c['ok'] for c in case_checks),
                       'checks': case_checks})

    elapsed = time.monotonic() - started
    report = {
        'schema': SCHEMA,
        'created_at_utc': utc_now(),
        'elapsed_s': elapsed,
        'all_ok': all(c['ok'] for c in checks),
        'checks': checks,
        'records': records,
    }
    (selftest_dir / 'selftest.json').write_text(json.dumps(report, indent=2) + '\n')
    for check in checks:
        print(('PASS' if check['ok'] else 'FAIL'), 'selftest', check['name'],
              '' if check['ok'] else check['checks'], flush=True)
    print('SELFTEST', 'OK' if report['all_ok'] else 'FAILED',
          f'({elapsed:.2f}s, {selftest_dir})', flush=True)
    return 0 if report['all_ok'] else 1


def write_inputs(run_dir: Path) -> tuple[dict[str, Path], Path, list[Path]]:
    inputs = run_dir / 'inputs'
    inputs.mkdir(parents=True, exist_ok=True)
    batch = inputs / 'batch.metta'
    batch.write_text(''.join(query + '\n' for query in CASES))
    cold = []
    for i, query in enumerate(CASES):
        path = inputs / f'cold_{i:02d}.metta'
        path.write_text(query + '\n')
        cold.append(path)
    mapping = {'batch': batch, **{f'cold_{i:02d}': p for i, p in enumerate(cold)}}
    return mapping, batch, cold


def run_matrix(root: Path, out_root: Path, *, image: str | None, cap: float,
               iterations: int, affinity: str, term_grace: float,
               fail_fast: bool, requested_run_id: str | None) -> int:
    rid = requested_run_id or run_id()
    run_dir = out_root / f'run-{rid}'
    run_dir.mkdir(parents=True, exist_ok=False)
    raw_dir = run_dir / 'raw'
    raw_dir.mkdir()
    input_map, batch_path, cold_paths = write_inputs(run_dir)

    roles = role_argv(root)
    prov = provenance(root, run_dir, image, roles, input_map, cap, affinity)
    (run_dir / 'provenance.json').write_text(json.dumps(prov, indent=2) + '\n')
    oracle = materialise_oracle()
    (run_dir / 'oracle.json').write_text(json.dumps(oracle, indent=2) + '\n')

    samples_f = (run_dir / 'samples.jsonl').open('x')
    blocks_f = (run_dir / 'blocks.jsonl').open('x')
    sample_index = 0
    blocks: list[dict] = []
    all_records: list[dict] = []
    started = time.monotonic()
    failures: list[dict] = []

    try:
        for iteration in range(iterations):
            rotated = list(ROLE_ORDER)
            shift = iteration % len(ROLE_ORDER)
            rotated = rotated[shift:] + rotated[:shift]
            conditions = ['batch', 'cold'] if iteration % 2 == 0 else ['cold', 'batch']
            for role in rotated:
                for condition in conditions:
                    if condition == 'batch':
                        work = [(None, batch_path, list(range(N_CASES)))]
                    else:
                        work = [(i, cold_paths[i], [i]) for i in range(N_CASES)]
                    block_samples = []
                    for case_index, source, oracle_indices in work:
                        expected = expected_for(role, oracle_indices)
                        argv = list(roles[role]) + [str(source)]
                        rec = capture_process(
                            argv, timeout_s=cap, cwd=str(root), env=dict(os.environ),
                            affinity=affinity, term_grace_s=term_grace,
                        )
                        stdout_text = rec.pop('stdout_text', '')
                        stderr_text = rec.pop('stderr_text', '')
                        stdout_raw = rec.pop('stdout_raw', b'')
                        stderr_raw = rec.pop('stderr_raw', b'')
                        expected_ok = (
                            rec['returncode'] == 0
                            and rec['utf8_ok']
                            and rec['stdout_lines'] == expected
                        )
                        rec.update({
                            'run_id': rid,
                            'sample_index': sample_index,
                            'iteration': iteration,
                            'warmup': iteration == 0,
                            'role': role,
                            'condition': condition,
                            'case_index': case_index,
                            'case_id': 'batch_all' if case_index is None else f'case_{case_index:02d}',
                            'input': source.name,
                            'input_sha256': sha256_file(source),
                            'expected_lines': expected,
                            'oracle_ok': expected_ok,
                        })
                        if rec['status'] == 'ok' and not expected_ok:
                            rec['status'] = 'wrong_answer'
                        if rec['status'] != 'ok':
                            failures.append({key: rec[key] for key in (
                                'sample_index', 'iteration', 'role', 'condition',
                                'case_id', 'status', 'returncode', 'signal', 'timed_out',
                                'utf8_ok', 'launch_error')})
                        stem = (
                            f'{iteration:02d}_{role}_{condition}_'
                            f'{case_index if case_index is not None else "all"}'
                        )
                        stdout_rel = f'raw/{stem}.stdout'
                        stderr_rel = f'raw/{stem}.stderr'
                        (run_dir / stdout_rel).write_bytes(stdout_raw)
                        (run_dir / stderr_rel).write_bytes(stderr_raw)
                        rec['stdout_path'] = stdout_rel
                        rec['stderr_path'] = stderr_rel
                        # keep full decoded text out of the JSONL (raw files hold it)
                        rec.pop('stdout_lines', None)
                        rec.pop('expected_lines', None)
                        rec['stdout_line_sha256'] = sha256_bytes(
                            '\n'.join(stdout_text.splitlines()).encode())
                        rec['expected_line_sha256'] = sha256_bytes(
                            '\n'.join(expected).encode())
                        samples_f.write(json.dumps(rec) + '\n')
                        samples_f.flush()
                        all_records.append(rec)
                        block_samples.append(rec)
                        print(f'[{sample_index:03d}] it={iteration} {role} {condition} '
                              f'{rec["case_id"]} {rec["status"]} {rec["wall_s"]:.4f}s',
                              flush=True)
                        sample_index += 1
                    block = {
                        'iteration': iteration,
                        'warmup': iteration == 0,
                        'role': role,
                        'condition': condition,
                        'sample_indices': [s['sample_index'] for s in block_samples],
                        'wall_s': sum(s['wall_s'] for s in block_samples),
                        'cpu_total_s': sum(s['cpu_total_s'] or 0.0 for s in block_samples),
                        'peak_rss_kb_max': max((s['peak_rss_kb'] or 0) for s in block_samples),
                        'correct': all(s['status'] == 'ok' for s in block_samples),
                        'status_counts': {
                            status: sum(1 for s in block_samples if s['status'] == status)
                            for status in sorted({s['status'] for s in block_samples})
                        },
                    }
                    blocks_f.write(json.dumps(block) + '\n')
                    blocks_f.flush()
                    blocks.append(block)
                    print(f'BLOCK it={iteration} {role} {condition} '
                          f'{block["wall_s"]:.4f}s correct={block["correct"]}', flush=True)
                    if fail_fast and not block['correct']:
                        raise SystemExit('--fail-fast: block failed')
    finally:
        samples_f.close()
        blocks_f.close()

    elapsed = time.monotonic() - started
    measured = [b for b in blocks if not b['warmup']]
    medians = {}
    for role in ROLE_ORDER:
        for condition in ('batch', 'cold'):
            vals = [b['wall_s'] for b in measured
                    if b['role'] == role and b['condition'] == condition]
            cpu_vals = [b['cpu_total_s'] for b in measured
                        if b['role'] == role and b['condition'] == condition]
            rss_vals = [b['peak_rss_kb_max'] for b in measured
                        if b['role'] == role and b['condition'] == condition]
            if vals:
                medians[f'{role}_{condition}'] = {
                    'wall_s': statistics.median(vals),
                    'cpu_total_s': statistics.median(cpu_vals),
                    'peak_rss_kb': statistics.median(rss_vals),
                    'n_blocks': len(vals),
                }

    derived = {}
    for role in ROLE_ORDER:
        key_batch = f'{role}_batch'
        key_cold = f'{role}_cold'
        if key_batch in medians and key_cold in medians:
            batch = medians[key_batch]['wall_s']
            cold = medians[key_cold]['wall_s']
            startup = (cold - batch) / (N_CASES - 1)
            derived[role] = {
                'batch_block_wall_s': batch,
                'cold_block_wall_s': cold,
                'batch_minus_cold_s': batch - cold,
                'estimated_per_process_startup_s': startup,
                'estimated_marginal_per_query_s': (batch - startup) / N_CASES,
                'note': ('rough linear model: cold = N startups + N queries; '
                         'batch = 1 startup + N queries'),
            }

    status_counts: dict[str, int] = {}
    for rec in all_records:
        status_counts[rec['status']] = status_counts.get(rec['status'], 0) + 1
    summary = {
        'schema': SCHEMA,
        'run_id': rid,
        'created_at_utc': utc_now(),
        'finished_at_utc': utc_now(),
        'elapsed_s': elapsed,
        'iterations': iterations,
        'cases': N_CASES,
        'timeout_cap_s': cap,
        'oracle': 'strict-duplicate-order',
        'semantics': {
            'cold': (
                'Each query runs in a fresh process. Wall time includes process '
                'startup, parse/compile setup and one query; the cold block is the '
                'sum of ten independent processes.'
            ),
            'batch': (
                'All ten queries run in one process. Wall time includes one startup '
                'plus ten queries; comparing it with the cold block separates fixed '
                'per-process cost from amortised query cost.'
            ),
            'warning': (
                'Batch and cold are different experimental units: batch has one '
                'startup, cold has ten. Do not compare a single cold sample with the '
                'batch total; compare the cold block sum with the batch block.'
            ),
        },
        'medians_excluding_warmup': medians,
        'derived': derived,
        'status_counts': status_counts,
        'sample_count': len(all_records),
        'blocks_total': len(blocks),
        'blocks_correct': sum(1 for b in blocks if b['correct']),
        'blocks_failed': sum(1 for b in blocks if not b['correct']),
        'measured_blocks_correct': sum(1 for b in measured if b['correct']),
        'measured_blocks_total': len(measured),
        'failures': failures,
        'provenance_path': 'provenance.json',
        'oracle_path': 'oracle.json',
        'samples_path': 'samples.jsonl',
        'blocks_path': 'blocks.jsonl',
    }
    (run_dir / 'summary.json').write_text(json.dumps(summary, indent=2) + '\n')
    try:
        (out_root / 'LATEST').write_text(rid + '\n')
    except OSError:
        pass

    print('SUMMARY', json.dumps({
        'run_dir': str(run_dir),
        'measured_blocks_correct': f'{summary["measured_blocks_correct"]}/'
                                   f'{summary["measured_blocks_total"]}',
        'status_counts': status_counts,
    }), flush=True)
    for key, value in medians.items():
        print(f'MEDIAN {key}: wall={value["wall_s"]:.6f}s '
              f'cpu={value["cpu_total_s"]:.6f}s rss={value["peak_rss_kb"]:.0f}KB', flush=True)
    ok = summary['blocks_failed'] == 0 and summary['measured_blocks_total'] > 0
    return 0 if ok else 2


def default_root() -> Path:
    if Path('/project').exists():
        return Path('/project')
    return Path(__file__).resolve().parents[3]


def default_out(root: Path) -> Path:
    return root / '.scratch/wam-component-profiling/multiquery/artifacts-v2'


def main(argv: list[str] | None = None) -> int:
    root_default = default_root()
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--root', default=str(root_default))
    parser.add_argument('--out', default=None,
                        help='output root (default: <root>/.scratch/.../artifacts-v2)')
    parser.add_argument('--run-id', default=None)
    parser.add_argument('--image', default=os.environ.get('MORK_IMAGE'))
    parser.add_argument('--timeout-cap', type=float, default=30.0, dest='cap')
    parser.add_argument('--iterations', type=int, default=7)
    parser.add_argument('--affinity', default='0', help="taskset CPU list, or 'none'")
    parser.add_argument('--term-grace', type=float, default=0.5)
    parser.add_argument('--fail-fast', action='store_true')
    parser.add_argument('--selftest', action='store_true')
    args = parser.parse_args(argv)

    root = Path(args.root)
    out_root = Path(args.out) if args.out else default_out(root)
    out_root.mkdir(parents=True, exist_ok=True)

    if args.selftest:
        return run_selftest(out_root)

    if not root.exists():
        parser.error(f'root does not exist: {root}')
    return run_matrix(
        root, out_root,
        image=args.image,
        cap=args.cap,
        iterations=args.iterations,
        affinity=args.affinity,
        term_grace=args.term_grace,
        fail_fast=args.fail_fast,
        requested_run_id=args.run_id,
    )


if __name__ == '__main__':
    sys.exit(main())
