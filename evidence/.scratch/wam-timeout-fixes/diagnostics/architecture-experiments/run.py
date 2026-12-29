import csv
import hashlib
import os
from pathlib import Path
import subprocess
import time

dst = Path.cwd()
repo = Path('/trial/active')
exe = Path('/trial/layer-verify/logs/active-baseline')
source = repo / 'examples'
inputs = dst / 'inputs'
inputs.mkdir(exist_ok=True)

def replace(text, before, after, expected_count=1):
    assert text.count(before) == expected_count, before
    return text.replace(before, after)

def put(name, text):
    (inputs/f'{name}.metta').write_text(text)
    return name

hol = (source/'holbenchmark.metta').read_text()
static = replace(hol, '($f $x)', '(+ 1 $x)', 2)
static = replace(static, '($f $init $x)', '(+ $init $x)')
static = replace(static, '($f $n)', '(+ 1 $n)')
verdicts = [line for line in (repo/'tests/golden/holbenchmark.expected').read_text().splitlines() if not line.startswith('#')]

def one_test(text, which):
    index = -1
    lines = []
    for line in text.splitlines():
        if line.startswith('!'):
            index += 1
            if index != which:
                continue
        lines.append(line)
    assert index == 3
    return '\n'.join(lines) + '\n'

scale = (source/'scale.metta').read_text().split('!(test ')[0]
scale += '''!(addK 100000)
!(test (length (collapse (match &self (r 42 2) (r 42 2)))) 1)
'''
scale_ctl = replace(scale, '(add-atom &self (r $K $K10))', '(quote ())')
scale_ctl = replace(scale_ctl, '(r 42 2)))) 1)', '(r 42 2)))) 0)')
mate = (source/'matespacefast.metta').read_text()
mate = replace(mate, '(match &self (num $1) (num $1))', 'done')
mate = replace(mate, '!(test (length (collapse (mate-space-demo 19))) 1572862)',
    '''!(mate-space-demo 13)
!(test (length (collapse (match &self (num Z) (num Z)))) 1)
!(test (length (collapse (match &self (num (M Z)) (num (M Z))))) 1)''')
mate_ctl = mate
for op in 'MWC':
    mate_ctl = replace(mate_ctl, f'(add-atom &self (num ({op} $t)))', '(quote ())')
mate_ctl = replace(mate_ctl, '(num (M Z))))) 1)', '(num (M Z))))) 0)')
cases = [
    (put('scale-write', scale), put('scale-control', scale_ctl), ['[done]','[true]'], 12),
    (put('matespacefast-write', mate), put('matespacefast-control', mate_ctl), ['[done]','[true]','[true]'], 12),
]
for index, stage in enumerate(('map','fold','apply','poly')):
    if stage in ('map', 'poly'):
        n, previous, result = '250000', '1000000', '31250375000'
        dyn = one_test(hol, index)
        opt = one_test(static, index)
        def reduce(text):
            text = replace(text, previous, n, 2 if stage == 'map' else 1)
            return replace(text, '500001500000', result) if stage == 'poly' else text
        dyn, opt = reduce(dyn), reduce(opt)
    else:
        dyn, opt = one_test(hol, index), one_test(static, index)
        if stage == 'fold':
            dyn = replace(replace(dyn, '20000','5000'), '25500000','6375000')
            opt = replace(replace(opt, '20000','5000'), '25500000','6375000')
    cases.append((put(f'{stage}-generic', dyn), put(f'{stage}-static', opt), ['[true]'], 12))
full_cases = [
    ('hol-original', source/'holbenchmark.metta', verdicts),
    (put('hol-static', static), inputs/'hol-static.metta', verdicts),
]
print('# binary_sha256='+hashlib.file_digest(exe.open('rb'), 'sha256').hexdigest(), flush=True)
failed = False
with (dst/'results.tsv').open('w', newline='') as raw:
    writer = csv.writer(raw, delimiter='\t', lineterminator='\n')
    def emit(row):
        writer.writerow(row)
        raw.flush()
        print('\t'.join(map(str,row)),flush=True)
    emit(('fixture','sample','cap_s','exit','wall_s','cpu_s','rss_kib','fixture_verdict'))
    def run(name, f, check, cap, sample):
        global failed
        out, err = (dst / f'{name}-{sample}.{ext}' for ext in ('stdout','stderr'))
        start = time.monotonic()
        with out.open('wb') as stdout, err.open('wb') as stderr:
            with subprocess.Popen(['timeout',str(cap),exe,'--wam',f], cwd=repo, stdout=stdout, stderr=stderr) as proc:
                _, status, usage = os.wait4(proc.pid,0)
                proc.returncode = exit_code = os.waitstatus_to_exitcode(status)
        wall = time.monotonic()-start
        verdict = 'PASS' if exit_code == 0 and out.read_text().splitlines() == check else 'TIMEOUT' if exit_code == 124 else 'FAIL'
        failed |= verdict != 'PASS'
        emit((name,sample,cap,exit_code,f'{wall:.3f}',f'{usage.ru_utime+usage.ru_stime:.3f}',usage.ru_maxrss,verdict))
    for original, variant, check, cap in cases:
        for sample, names in enumerate(((original,variant),(variant,original)),1):
            for name in names:
                run(name, inputs/f'{name}.metta',check,cap,sample)
    if not failed:
        for name, fixture, check in full_cases:
            run(name, fixture, check, 35, 1)
raise SystemExit(int(failed))
