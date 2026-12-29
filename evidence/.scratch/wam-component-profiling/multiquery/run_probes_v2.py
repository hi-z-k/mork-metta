#!/usr/bin/env python3
"""Versioned matched-probe suite using the schema-v2 capture path.

Runs only the probe files that the reviewed RESULTS.md established as
semantically equivalent across historical WAM, current WAM and VM.  The
excluded probe files are listed in the oracle but deliberately not scored.
Every probe is a separate fresh process (cold by construction).

Usage (host selftest is in run_v2.py; this suite needs the parity container)::

    podman run --rm -v "$PWD:/project:ro" \
      -v "$PWD/.scratch/wam-component-profiling/multiquery/artifacts-v2:/out:rw" \
      localhost/mork-parity@sha256:794a... \
      python3 /project/.scratch/wam-component-profiling/multiquery/run_probes_v2.py \
        --root /project --out /out --image localhost/mork-parity@sha256:794a...
"""
from __future__ import annotations

import argparse
import json
import os
import statistics
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import run_v2 as core  # noqa: E402

PROBE_EXPECTED: dict[str, dict[str, list[str]]] = {
    '01_superpose_dup.metta': {
        'historical_wam': ['[(1 2 2 3)]'],
        'current_wam': ['[(1 2 2 3)]'],
        'vm': ['(1 2 2 3)'],
    },
    '04_superpose_order.metta': {
        'historical_wam': ['[(z a z m a)]'],
        'current_wam': ['[(z a z m a)]'],
        'vm': ['(z a z m a)'],
    },
    '05_empty.metta': {
        'historical_wam': ['[()]'],
        'current_wam': ['[()]'],
        'vm': ['()'],
    },
    '06_nested.metta': {
        'historical_wam': ['[((r a) (r b))]'],
        'current_wam': ['[((r a) (r b))]'],
        'vm': ['((r a) (r b))'],
    },
    '07_two_queries.metta': {
        'historical_wam': ['[(x y)]', '[(z)]'],
        'current_wam': ['[(x y)]', '[(z)]'],
        'vm': ['(x y)', '(z)'],
    },
}

# Not comparable in the reviewed RESULTS.md.  Kept as documented exclusions,
# not scored here; the exploratory raw outputs are preserved separately.
PROBE_EXCLUDED = {
    '02_collapse_match.metta': 'duplicate/order mismatch',
    '03_match_multi.metta': 'count+format mismatch; VM bare match returns first only',
    '02b_collapse_match_nodup.metta': 'VM order differs',
    '03b_match_multi_nodup.metta': 'VM returns only first answer',
}


def probe_oracle() -> dict:
    return {
        'schema': core.SCHEMA,
        'kind': 'strict-duplicate-order-probes',
        'description': (
            'Matched probe files from the reviewed RESULTS.md: exact answer count, '
            'order and duplicate multiplicity. Each sample is one fresh process.'
        ),
        'cases': [
            {'id': name, 'path': f'probes/{name}', 'expected': PROBE_EXPECTED[name]}
            for name in PROBE_EXPECTED
        ],
        'excluded_not_scored': PROBE_EXCLUDED,
    }


def run(root: Path, out_root: Path, *, image: str | None, cap: float, iterations: int,
        affinity: str, term_grace: float, fail_fast: bool,
        requested_run_id: str | None) -> int:
    rid = requested_run_id or core.run_id()
    run_dir = out_root / f'probes-{rid}'
    run_dir.mkdir(parents=True, exist_ok=False)
    raw_dir = run_dir / 'raw'
    raw_dir.mkdir()
    probe_dir = Path(__file__).resolve().parent / 'probes'
    missing = [name for name in PROBE_EXPECTED if not (probe_dir / name).exists()]
    if missing:
        raise SystemExit(f'missing probe files: {missing}')
    input_map = {name: probe_dir / name for name in PROBE_EXPECTED}
    roles = core.role_argv(root)
    oracle = probe_oracle()
    prov = core.provenance(root, run_dir, image, roles, input_map, cap, affinity,
                           oracle_obj=oracle)
    (run_dir / 'provenance.json').write_text(json.dumps(prov, indent=2) + '\n')
    (run_dir / 'oracle.json').write_text(json.dumps(oracle, indent=2) + '\n')

    samples_f = (run_dir / 'samples.jsonl').open('x')
    blocks_f = (run_dir / 'blocks.jsonl').open('x')
    sample_index = 0
    blocks: list[dict] = []
    records: list[dict] = []
    failures: list[dict] = []
    started = time.monotonic()
    try:
        for iteration in range(iterations):
            shift = iteration % len(core.ROLE_ORDER)
            rotated = list(core.ROLE_ORDER)[shift:] + list(core.ROLE_ORDER)[:shift]
            for role in rotated:
                block_samples = []
                for name, expected_by_role in PROBE_EXPECTED.items():
                    source = probe_dir / name
                    expected = expected_by_role[role]
                    rec = core.capture_process(
                        list(roles[role]) + [str(source)], timeout_s=cap, cwd=str(root),
                        env=dict(os.environ), affinity=affinity, term_grace_s=term_grace,
                    )
                    stdout_text = rec.pop('stdout_text', '')
                    stdout_raw = rec.pop('stdout_raw', b'')
                    stderr_raw = rec.pop('stderr_raw', b'')
                    rec.pop('stderr_text', '')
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
                        'condition': 'probe',
                        'case_id': name,
                        'input': name,
                        'input_sha256': core.sha256_file(source),
                        'oracle_ok': expected_ok,
                    })
                    if rec['status'] == 'ok' and not expected_ok:
                        rec['status'] = 'wrong_answer'
                    if rec['status'] != 'ok':
                        failures.append({key: rec[key] for key in (
                            'sample_index', 'iteration', 'role', 'case_id', 'status',
                            'returncode', 'signal', 'timed_out', 'utf8_ok',
                            'launch_error')})
                    stem = f'{iteration:02d}_{role}_{Path(name).stem}'
                    stdout_rel = f'raw/{stem}.stdout'
                    stderr_rel = f'raw/{stem}.stderr'
                    (run_dir / stdout_rel).write_bytes(stdout_raw)
                    (run_dir / stderr_rel).write_bytes(stderr_raw)
                    rec['stdout_path'] = stdout_rel
                    rec['stderr_path'] = stderr_rel
                    rec['stdout_line_sha256'] = core.sha256_bytes(
                        '\n'.join(stdout_text.splitlines()).encode())
                    rec['expected_line_sha256'] = core.sha256_bytes(
                        '\n'.join(expected).encode())
                    rec.pop('stdout_lines', None)
                    samples_f.write(json.dumps(rec) + '\n')
                    samples_f.flush()
                    records.append(rec)
                    block_samples.append(rec)
                    print(f'[{sample_index:03d}] it={iteration} {role} probe {name} '
                          f'{rec["status"]} {rec["wall_s"]:.4f}s', flush=True)
                    sample_index += 1
                block = {
                    'iteration': iteration,
                    'warmup': iteration == 0,
                    'role': role,
                    'condition': 'probe',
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
                print(f'BLOCK it={iteration} {role} probe {block["wall_s"]:.4f}s '
                      f'correct={block["correct"]}', flush=True)
                if fail_fast and not block['correct']:
                    raise SystemExit('--fail-fast: block failed')
    finally:
        samples_f.close()
        blocks_f.close()

    elapsed = time.monotonic() - started
    measured = [b for b in blocks if not b['warmup']]
    measured_records = [r for r in records if not r['warmup']]
    per_role = {}
    for role in core.ROLE_ORDER:
        selected = [b for b in measured if b['role'] == role]
        if selected:
            per_role[role] = {
                'median_block_wall_s': statistics.median(b['wall_s'] for b in selected),
                'cpu_total_s_median_block': statistics.median(
                    b['cpu_total_s'] for b in selected),
                'peak_rss_kb_median_block_max': statistics.median(
                    b['peak_rss_kb_max'] for b in selected),
                'n_blocks': len(selected),
            }
    per_probe_role = {}
    for name in PROBE_EXPECTED:
        for role in core.ROLE_ORDER:
            selected = [r for r in measured_records
                        if r['role'] == role and r['case_id'] == name]
            if selected:
                per_probe_role[f'{name}__{role}'] = {
                    'median_wall_s': statistics.median(r['wall_s'] for r in selected),
                    'median_cpu_total_s': statistics.median(
                        r['cpu_total_s'] for r in selected),
                    'median_peak_rss_kb': statistics.median(
                        r['peak_rss_kb'] for r in selected),
                    'n': len(selected),
                }
    status_counts: dict[str, int] = {}
    for rec in records:
        status_counts[rec['status']] = status_counts.get(rec['status'], 0) + 1
    summary = {
        'schema': core.SCHEMA,
        'suite': 'matched-probes',
        'run_id': rid,
        'created_at_utc': core.utc_now(),
        'finished_at_utc': core.utc_now(),
        'elapsed_s': elapsed,
        'iterations': iterations,
        'timeout_cap_s': cap,
        'oracle': 'strict-duplicate-order',
        'matched_probes': list(PROBE_EXPECTED),
        'excluded_not_scored': PROBE_EXCLUDED,
        'semantics': {
            'condition': 'probe',
            'cold': (
                'Every probe is a separate fresh process (one or two queries per '
                'file), so each sample includes process startup. There is no batch '
                'variant here; the timing suite covers cold versus batch.'
            ),
        },
        'per_role': per_role,
        'per_probe_role': per_probe_role,
        'status_counts': status_counts,
        'sample_count': len(records),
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
        (out_root / 'LATEST_PROBES').write_text(rid + '\n')
    except OSError:
        pass
    print('PROBE SUMMARY', json.dumps({
        'run_dir': str(run_dir),
        'measured_blocks_correct': f'{summary["measured_blocks_correct"]}/'
                                   f'{summary["measured_blocks_total"]}',
        'status_counts': status_counts,
    }), flush=True)
    for key, value in per_role.items():
        print(f'PROBE MEDIAN {key}: block_wall={value["median_block_wall_s"]:.6f}s '
              f'rss={value["peak_rss_kb_median_block_max"]:.0f}KB', flush=True)
    ok = summary['blocks_failed'] == 0 and summary['measured_blocks_total'] > 0
    return 0 if ok else 2


def main(argv: list[str] | None = None) -> int:
    root_default = core.default_root()
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--root', default=str(root_default))
    parser.add_argument('--out', default=None)
    parser.add_argument('--run-id', default=None)
    parser.add_argument('--image', default=os.environ.get('MORK_IMAGE'))
    parser.add_argument('--timeout-cap', type=float, default=30.0, dest='cap')
    parser.add_argument('--iterations', type=int, default=7)
    parser.add_argument('--affinity', default='0')
    parser.add_argument('--term-grace', type=float, default=0.5)
    parser.add_argument('--fail-fast', action='store_true')
    args = parser.parse_args(argv)
    root = Path(args.root)
    out_root = Path(args.out) if args.out else core.default_out(root)
    out_root.mkdir(parents=True, exist_ok=True)
    if not root.exists():
        parser.error(f'root does not exist: {root}')
    return run(root, out_root, image=args.image, cap=args.cap,
               iterations=args.iterations, affinity=args.affinity,
               term_grace=args.term_grace, fail_fast=args.fail_fast,
               requested_run_id=args.run_id)


if __name__ == '__main__':
    sys.exit(main())
