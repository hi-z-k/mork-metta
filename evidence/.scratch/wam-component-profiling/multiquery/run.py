#!/usr/bin/env python3
"""Matched multi-answer benchmark probes for historical WAM, current WAM, and VM.

Runs only probes whose exact answer count/order/duplicates were independently
verified as semantically equivalent across all three roles. Unsupported or
mismatched cases are recorded and excluded from comparisons.

Usage (inside container, /project mounted ro, /out mounted rw):
  python3 /project/.scratch/wam-component-profiling/multiquery/run.py /out

Or locally (writes to --out dir): python3 run.py --out <dir>
"""
from __future__ import annotations
import argparse, hashlib, json, os, platform, statistics, subprocess, time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]  # /project or repo root
DEFAULT_OUT = ROOT / '.scratch/wam-component-profiling/multiquery/artifacts'

ROLES = {
    'historical_wam': [str(ROOT / '.scratch/wam-timeout-fixes/implementation-pass/logs/history-a-binary'), '--wam'],
    'current_wam':    [str(ROOT / '.scratch/wam-core/benchmark-63/bin/mork-metta'), '--wam'],
    'vm':             [str(ROOT / '.scratch/wam-core/benchmark-63/bin/mork-metta')],
}

# Only cases verified equivalent across all 3 roles (exact count/order/duplicates after role-specific formatting).
# Verification evidence: artifacts/verification.json and summary.json in this directory.
CASES = [
    {
        'id': 'superpose_dup_4',
        'probe': 'probes/01_superpose_dup.metta',
        'expected': {
            'historical_wam': ['[(1 2 2 3)]'],
            'current_wam':    ['[(1 2 2 3)]'],
            'vm':             ['(1 2 2 3)'],
        },
        'semantic_answers': ['1','2','2','3'],
        'notes': 'collapse(superpose) preserves duplicates and order; equivalent.',
    },
    {
        'id': 'superpose_order_dup_5',
        'probe': 'probes/04_superpose_order.metta',
        'expected': {
            'historical_wam': ['[(z a z m a)]'],
            'current_wam':    ['[(z a z m a)]'],
            'vm':             ['(z a z m a)'],
        },
        'semantic_answers': ['z','a','z','m','a'],
        'notes': 'order+duplicates preserved; equivalent.',
    },
    {
        'id': 'collapse_empty',
        'probe': 'probes/05_empty.metta',
        'expected': {
            'historical_wam': ['[()]'],
            'current_wam':    ['[()]'],
            'vm':             ['()'],
        },
        'semantic_answers': [],
        'notes': 'empty collapse; one collapsed empty result.',
    },
    {
        'id': 'collapse_match_nested_2',
        'probe': 'probes/06_nested.metta',
        'expected': {
            'historical_wam': ['[((r a) (r b))]'],
            'current_wam':    ['[((r a) (r b))]'],
            'vm':             ['((r a) (r b))'],
        },
        'semantic_answers': ['(r a)','(r b)'],
        'notes': 'collapse over match with nested values; no duplicates; equivalent.',
    },
    {
        'id': 'two_collapse_queries',
        'probe': 'probes/07_two_queries.metta',
        'expected': {
            'historical_wam': ['[(x y)]','[(z)]'],
            'current_wam':    ['[(x y)]','[(z)]'],
            'vm':             ['(x y)','(z)'],
        },
        'semantic_answers': [['x','y'],['z']],
        'notes': 'two queries in one file; per-query ordering preserved.',
    },
]

# Documented mismatches / unsupported-for-comparison cases (NOT benchmarked).
EXCLUDED = [
    {
        'id': 'collapse_match_dup_space',
        'probe': 'probes/02_collapse_match.metta',
        'reason': 'NOT equivalent across roles. Historical preserves duplicates/order [(a b b c)]. Current WAM drops duplicate [(a b c)]. VM drops duplicate and reorders [(a c b)].',
        'observed': {
            'historical_wam': ['[(a b b c)]'],
            'current_wam':    ['[(a b c)]'],
            'vm':             ['(a c b)'],
        },
    },
    {
        'id': 'match_multi_nocollapse_dup_space',
        'probe': 'probes/03_match_multi.metta',
        'reason': 'NOT equivalent. Historical [a,b,b,c] (4 answers, dup preserved). Current WAM [a,b,c] (dup dropped). VM emits only first answer [a] on separate lines; also different surface format.',
        'observed': {
            'historical_wam': ['[a, b, b, c]'],
            'current_wam':    ['[a, b, c]'],
            'vm':             ['a'],
        },
    },
    {
        'id': 'collapse_match_nodup_space',
        'probe': 'probes/02b_collapse_match_nodup.metta',
        'reason': 'No duplicates but VM ordering differs [(a c b)] vs WAMs [(a b c)]; not order-equivalent.',
        'observed': {
            'historical_wam': ['[(a b c)]'],
            'current_wam':    ['[(a b c)]'],
            'vm':             ['(a c b)'],
        },
    },
    {
        'id': 'match_multi_nocollapse_nodup_space',
        'probe': 'probes/03b_match_multi_nodup.metta',
        'reason': 'VM returns only first answer [a]; WAMs return all 3. Not count-equivalent.',
        'observed': {
            'historical_wam': ['[a, b, c]'],
            'current_wam':    ['[a, b, c]'],
            'vm':             ['a'],
        },
    },
]


def sha256(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def run_one(role: str, probe: Path, timeout_s: int = 30) -> dict:
    cmd = ROLES[role] + [str(probe)]
    t0 = time.monotonic_ns()
    p = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=timeout_s)
    wall = (time.monotonic_ns() - t0) / 1e9
    out = p.stdout.decode('utf-8', errors='replace')
    err = p.stderr.decode('utf-8', errors='replace')
    lines = [l for l in out.splitlines() if l.strip()]
    return {'exit': p.returncode, 'wall_s': wall, 'lines': lines,
            'stdout_sha256': hashlib.sha256(p.stdout).hexdigest(),
            'stderr_sha256': hashlib.sha256(p.stderr).hexdigest(),
            'stderr_head': err.strip()[:500]}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--out', default=str(DEFAULT_OUT))
    ap.add_argument('--iterations', type=int, default=5)
    ap.add_argument('--warmup', type=int, default=1)
    args = ap.parse_args()
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)

    meta = {
        'timestamp': time.strftime('%Y-%m-%dT%H:%M:%S%z'),
        'host': platform.node(),
        'kernel': platform.release(),
        'roles': {k: {'cmd': v, 'sha256': sha256(Path(v[0]))} for k,v in ROLES.items()},
        'cases': CASES,
        'excluded': EXCLUDED,
        'iterations': args.iterations,
        'warmup': args.warmup,
        'notes': [
            'Only equivalent cases are timed. Correctness verified on every run (exact lines).',
            'Each run is a fresh process (cold process per sample).',
            'Timing includes process startup+load+eval+teardown; no phase isolation.',
            'Single-run/small-sample exploratory measurement; not confirmatory.',
        ],
    }
    (out/'run_meta.json').write_text(json.dumps(meta, indent=2) + '\n')

    records = []
    # warmup
    for wi in range(args.warmup):
        for case in CASES:
            probe = ROOT / '.scratch/wam-component-profiling/multiquery' / case['probe']
            for role in ROLES:
                r = run_one(role, probe)
                ok = r['exit']==0 and r['lines']==case['expected'][role]
                records.append({'phase':'warmup','wi':wi,'case':case['id'],'role':role,'ok':ok,**r})
                print(json.dumps({'phase':'warmup','case':case['id'],'role':role,'ok':ok,'wall_s':round(r['wall_s'],4)}), flush=True)
                if not ok:
                    print('MISMATCH', case['id'], role, r['lines'], '!=', case['expected'][role], flush=True)

    # measured
    for it in range(args.iterations):
        for case in CASES:
            probe = ROOT / '.scratch/wam-component-profiling/multiquery' / case['probe']
            for role in ROLES:
                r = run_one(role, probe)
                ok = r['exit']==0 and r['lines']==case['expected'][role]
                rec = {'phase':'measured','iter':it,'case':case['id'],'role':role,'ok':ok,**r}
                records.append(rec)
                print(json.dumps({'phase':'measured','iter':it,'case':case['id'],'role':role,'ok':ok,'wall_s':round(r['wall_s'],4)}), flush=True)
                if not ok:
                    raise SystemExit(f"mismatch: {case['id']} {role} got {r['lines']}")

    (out/'timing_results.json').write_text(json.dumps(records, indent=2) + '\n')

    # summary
    summary = {'cases':{}, 'excluded': EXCLUDED, 'all_correct': all(r['ok'] for r in records)}
    for case in CASES:
        summary['cases'][case['id']] = {'semantic_answers': case['semantic_answers'], 'roles':{}}
        for role in ROLES:
            vals = [r['wall_s'] for r in records if r['phase']=='measured' and r['case']==case['id'] and r['role']==role and r['ok']]
            summary['cases'][case['id']]['roles'][role] = {
                'n': len(vals),
                'median_s': statistics.median(vals) if vals else None,
                'min_s': min(vals) if vals else None,
                'max_s': max(vals) if vals else None,
                'all_correct': all(r['ok'] for r in records if r['case']==case['id'] and r['role']==role),
            }
    (out/'timing_summary.json').write_text(json.dumps(summary, indent=2) + '\n')
    print('DONE', json.dumps({'all_correct': summary['all_correct'], 'cases': list(summary['cases'].keys())}))

if __name__ == '__main__':
    main()
