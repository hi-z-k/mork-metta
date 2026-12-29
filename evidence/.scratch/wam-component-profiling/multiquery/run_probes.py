#!/usr/bin/env python3
import hashlib, json, os, subprocess, sys, time
from pathlib import Path

ROOT = Path('/project')
OUT = ROOT / '.scratch/wam-component-profiling/multiquery/artifacts'
PROBES = ROOT / '.scratch/wam-component-profiling/multiquery/probes'
ROLES = {
    'historical_wam': [str(ROOT / '.scratch/wam-timeout-fixes/implementation-pass/logs/history-a-binary'), '--wam'],
    'current_wam': [str(ROOT / '.scratch/wam-core/benchmark-63/bin/mork-metta'), '--wam'],
    'vm': [str(ROOT / '.scratch/wam-core/benchmark-63/bin/mork-metta')],
}

# Expected outputs are verified manually per-probe below (independent semantic check).
# For each probe we record raw stdout lines and then a normalized answer list.
# Normalization: for WAM, each answer line is [<expr>] or bracketed list; for VM, raw expr.
# We keep raw and also parse to a Python-level structure for comparison.

def sha256(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()

def parse_wam_lines(stdout: str):
    # WAM prints one answer per line; collapse returns [ ( ... ) ] as a single line.
    # match multi may print [a, b, b, c] or similar.
    lines = [l.rstrip('\n') for l in stdout.splitlines() if l.strip()]
    return lines

def parse_vm_lines(stdout: str):
    lines = [l.rstrip('\n') for l in stdout.splitlines() if l.strip()]
    return lines

def normalize(lines, role):
    # Return list of raw answer lines as-is; comparison done per-probe with explicit expected.
    return lines

def run_one(role, probe_path):
    cmd = ROLES[role] + [str(probe_path)]
    t0 = time.monotonic_ns()
    p = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=30)
    wall = (time.monotonic_ns() - t0) / 1e9
    stdout = p.stdout.decode('utf-8', errors='replace')
    stderr = p.stderr.decode('utf-8', errors='replace')
    lines = [l for l in stdout.splitlines() if l.strip()]
    return {
        'role': role,
        'probe': probe_path.name,
        'cmd': cmd,
        'exit': p.returncode,
        'wall_s': wall,
        'stdout': stdout,
        'stderr': stderr,
        'lines': lines,
        'stdout_sha256': hashlib.sha256(p.stdout).hexdigest(),
    }

def main():
    OUT.mkdir(parents=True, exist_ok=True)
    probes = sorted(PROBES.glob('*.metta'))
    results = []
    for probe in probes:
        for role in ['historical_wam','current_wam','vm']:
            r = run_one(role, probe)
            # save raw
            base = OUT / f"{probe.stem}__{role}"
            base.with_suffix('.stdout.txt').write_text(r['stdout'])
            base.with_suffix('.stderr.txt').write_text(r['stderr'])
            # store compact record
            rec = {k:v for k,v in r.items() if k not in ('stdout','stderr')}
            results.append(rec)
            print(json.dumps({'probe': probe.name, 'role': role, 'exit': r['exit'], 'lines': r['lines']}), flush=True)
    (OUT / 'probe_results.json').write_text(json.dumps(results, indent=2) + '\n')

    # Independent expected answers (hand-verified semantic oracle)
    # Format: list of answer-lines as printed by each role.
    expected = {
        '01_superpose_dup.metta': {
            'historical_wam': ['[(1 2 2 3)]'],
            'current_wam':    ['[(1 2 2 3)]'],
            'vm':             ['(1 2 2 3)'],
        },
        '02_collapse_match.metta': {
            # collapse over match results: duplicates and order matter
            'historical_wam': ['[(a b b c)]'],
            'current_wam':    ['[(a b b c)]'],
            'vm':             ['(a b b c)'],
        },
        '03_match_multi.metta': {
            # multi-answer query (no collapse): 4 answers including duplicate
            'historical_wam': ['[a, b, b, c]'],
            'current_wam':    ['[a, b, b, c]'],
            'vm':             ['a', 'b', 'b', 'c'],
        },
        '04_superpose_order.metta': {
            'historical_wam': ['[(z a z m a)]'],
            'current_wam':    ['[(z a z m a)]'],
            'vm':             ['(z a z m a)'],
        },
        '05_empty.metta': {
            'historical_wam': ['[()]'],
            'current_wam':    ['[()]'],
            'vm':             ['()'],
        },
        '06_nested.metta': {
            'historical_wam': ['[((r a) (r b))]'],
            'current_wam':    ['[((r a) (r b))]'],
            'vm':             ['((r a) (r b))'],
        },
        '07_two_queries.metta': {
            'historical_wam': ['[(x y)]', '[(z)]'],
            'current_wam':    ['[(x y)]', '[(z)]'],
            'vm':             ['(x y)', '(z)'],
        },
    }

    checks = []
    for probe_name, per_role in expected.items():
        for role, exp_lines in per_role.items():
            rec = next((r for r in results if r['probe']==probe_name and r['role']==role), None)
            if rec is None:
                checks.append({'probe':probe_name,'role':role,'ok':False,'reason':'missing'})
                continue
            ok = rec['exit']==0 and rec['lines']==exp_lines
            checks.append({'probe':probe_name,'role':role,'ok':ok,'exit':rec['exit'],
                           'expected':exp_lines,'actual':rec['lines']})
    (OUT / 'verification.json').write_text(json.dumps(checks, indent=2) + '\n')

    # Summary
    ok_all = all(c['ok'] for c in checks)
    summary = {
        'all_ok': ok_all,
        'total_checks': len(checks),
        'passed': sum(1 for c in checks if c['ok']),
        'failed': [c for c in checks if not c['ok']],
        'binaries': {k: sha256(v[0]) for k,v in ROLES.items()},
        'probes': {p.name: sha256(p) for p in probes},
    }
    (OUT / 'summary.json').write_text(json.dumps(summary, indent=2) + '\n')
    print('SUMMARY', json.dumps({'all_ok':ok_all,'passed':summary['passed'],'total':len(checks)}))
    if not ok_all:
        for c in checks:
            if not c['ok']:
                print('FAIL', c['probe'], c['role'], 'expected=', c.get('expected'), 'actual=', c.get('actual'), 'exit=', c.get('exit'))
        sys.exit(1)

if __name__ == '__main__':
    main()
