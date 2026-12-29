#!/usr/bin/env python3
import hashlib,itertools,json,os,pathlib,platform,subprocess,time,statistics
B=pathlib.Path('/bench'); out=pathlib.Path('/out'); out.mkdir(exist_ok=True)
manifest=json.loads((B/'manifest.json').read_text()); cases={c['id']:c for c in manifest['cases']}
ids=['fib_15','fib_25','foldallmatch_100_broad','foldallmatch_1000_selective','foldallspacecount_1000_broad','peano_20','permutations_4','comp_c1_parse_2000_facts','comp_c2_compile_50_a4','comp_c3_direct_loop_5000','comp_c5_space_mutate_1000','comp_c6_repr_build_1000']
roles={'historical':['/historical','--wam'],'current_wam':['/bench/bin/mork-metta','--wam'],'vm':['/bench/bin/mork-metta']}
def sha(p):return hashlib.sha256(pathlib.Path(p).read_bytes()).hexdigest()
meta={'manifest_sha256':sha(B/'manifest.json'),'binaries':{'historical_sha256':sha('/historical'),'current_sha256':sha(B/'bin/mork-metta')},'image':'localhost/mork-parity@sha256:794a6fce4f471efeafdfa5a1408b145f628fa1d5ad00b84b1b9c7c7027d9487f','affinity':[0],'kernel':platform.uname()._asdict(),'orders':'all six permutations once per case; warmup each role','scope':'exploratory; historical build features/flags not fully established; one block per case'}
(out/'metadata.json').write_text(json.dumps(meta,indent=2)); f=(out/'results.jsonl').open('x')
def run(case,role,phase,order):
 c=cases[case]; path=B/'inputs'/pathlib.Path(c['container_path']).name
 assert sha(path)==c['sha256']; args=roles[role]+[str(path)]; t=time.monotonic(); load=os.getloadavg()
 try:
  p=subprocess.run(args,cwd='/repo',stdout=subprocess.PIPE,stderr=subprocess.PIPE,timeout=c['cap_s'],preexec_fn=lambda:os.sched_setaffinity(0,{0})); rc=p.returncode; stdout=p.stdout; stderr=p.stderr; timeout=False
 except subprocess.TimeoutExpired as e:
  rc=None; stdout=e.stdout or b''; stderr=e.stderr or b''; timeout=True
 elapsed=time.monotonic()-t; expected=c['expected']['values'][0]; actual=stdout.decode(errors='replace').strip(); wanted=expected if role=='vm' else '['+expected+']'; verdict='PASS' if rc==0 and actual==wanted else ('TIMEOUT' if timeout else 'FAIL')
 stem=f'{case}-{phase}-{order}-{role}'; (out/(stem+'.stdout')).write_bytes(stdout); (out/(stem+'.stderr')).write_bytes(stderr)
 rec={'case':case,'role':role,'phase':phase,'order':order,'elapsed_s':elapsed,'returncode':rc,'verdict':verdict,'input_sha256':c['sha256'],'stdout_sha256':hashlib.sha256(stdout).hexdigest(),'loadavg':load,'timeout_s':c['cap_s']}; f.write(json.dumps(rec)+'\n');f.flush();os.fsync(f.fileno()); print(case,phase,order,role,verdict,round(elapsed,3),flush=True)
for case in ids:
 for role in roles:run(case,role,'warmup',0)
 for i,order in enumerate(itertools.permutations(roles),1):
  for role in order:run(case,role,'measured',i)
f.close()
