import os
from pathlib import Path
import subprocess
import time

root = Path('/trial/active')
exe = Path('/trial/layer-verify/logs/active-baseline')
cases = [
    ('scale', '100000','1000000',['[done]','[true]'],10),
    ('matespacefast','demo 13','demo 19',['[done]','[true]','[true]'],10),
]
print('fixture\tcap_s\texit\twall_s\tcpu_s\trss_kib\tverdict', flush=True)
failed = False
for case, before, after, expected, cap in cases:
    for mode in ('control','write'):
        name = f'{case}-{mode}-full'
        source = Path(f'inputs/{case}-{mode}.metta').read_text()
        assert source.count(before) == 1
        fixture = Path(f'inputs/{name}.metta').resolve()
        fixture.write_text(source.replace(before,after))
        start = time.monotonic()
        out = Path(f'{name}.stdout')
        with out.open('wb') as stdout, open(f'{name}.stderr','wb') as stderr:
            with subprocess.Popen(['timeout',str(cap),exe,'--wam',fixture], cwd=root, stdout=stdout, stderr=stderr) as proc:
                _, status, usage = os.wait4(proc.pid,0)
                proc.returncode = rc = os.waitstatus_to_exitcode(status)
        wall = time.monotonic()-start
        verdict = 'PASS' if rc == 0 and out.read_text().splitlines() == expected else 'TIMEOUT' if rc == 124 else 'FAIL'
        failed |= verdict == 'FAIL'
        print(f'{name}\t{cap}\t{rc}\t{wall:.3f}\t{usage.ru_utime+usage.ru_stime:.3f}\t{usage.ru_maxrss}\t{verdict}', flush=True)
raise SystemExit(int(failed))
