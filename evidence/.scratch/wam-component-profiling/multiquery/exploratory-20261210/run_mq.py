import hashlib, json, subprocess, time
from pathlib import Path
ROOT=Path('/project')
PROBES=ROOT/'.scratch/wam-component-profiling/multiquery/probes'
ROLES={
 'historical_wam':[str(ROOT/'.scratch/wam-timeout-fixes/implementation-pass/logs/history-a-binary'),'--wam'],
 'current_wam':[str(ROOT/'.scratch/wam-core/benchmark-63/bin/mork-metta'),'--wam'],
 'vm':[str(ROOT/'.scratch/wam-core/benchmark-63/bin/mork-metta')],
}
def sha(p): return hashlib.sha256(Path(p).read_bytes()).hexdigest()
results=[]
for probe in sorted(PROBES.glob('*.metta')):
    for role,cmd in ROLES.items():
        t0=time.monotonic_ns()
        p=subprocess.run(cmd+[str(probe)], stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=30)
        wall=(time.monotonic_ns()-t0)/1e9
        out=p.stdout.decode('utf-8',errors='replace')
        err=p.stderr.decode('utf-8',errors='replace')
        lines=[l for l in out.splitlines() if l.strip()]
        results.append({'probe':probe.name,'role':role,'exit':p.returncode,'wall_s':wall,'lines':lines,'stdout_sha256':hashlib.sha256(p.stdout).hexdigest(),'stderr':err.strip()})
        print(json.dumps({'probe':probe.name,'role':role,'exit':p.returncode,'wall_s':round(wall,4),'lines':lines}), flush=True)
print('===JSON===')
print(json.dumps({'binaries':{k:sha(v[0]) for k,v in ROLES.items()}, 'probes':{p.name:sha(p) for p in sorted(PROBES.glob('*.metta'))}, 'results':results}, indent=2))
