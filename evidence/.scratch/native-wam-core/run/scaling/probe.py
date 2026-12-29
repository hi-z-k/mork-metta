import sys, subprocess, time, hashlib, pathlib, json
d=pathlib.Path(__file__).resolve().parent
for n in (0,1000,5000,10000,20000):
 for case,expr in [('load',''),('outer','!(collapse (match &self (jn $x) $x))'),('join','!(collapse (match &self (jn $x) (match &self (jrnone $x) $x)))')]:
  path=d/f'{case}-{n}.metta'
  path.write_text(''.join(f'(jn {i})\n' for i in range(1,n+1))+'(jrnone nomatch)\n'+expr+'\n')
  for engine in sys.argv[1:]:
   cmd=[engine]+([] if engine.endswith('mork-metta') else ['--wam'])+[str(path)]
   start=time.monotonic()
   p=subprocess.run(['taskset','-c','0',*cmd],capture_output=True,timeout=60,check=True)
   print(json.dumps([n,case,engine,round(1000*(time.monotonic()-start),1),hashlib.sha256(p.stdout).hexdigest(),p.stderr[:100].decode()]),flush=True)
