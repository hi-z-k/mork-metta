import subprocess,time,os,signal
root='/work/.scratch/wam-timeout-fixes/'
bins=[('baseline',root+'active/target/release/mork-metta'),('candidate',root+'ticket21/integration/combined-mork-metta')]
for pair in range(3):
 for role,binary in (bins if pair % 2 == 0 else bins[::-1]):
  other=[]
  try:
   for fixture in ['hyperpose_primes','peano','scale']:
    other.append(subprocess.Popen([binary,'--wam','examples/'+fixture+'.metta'],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,start_new_session=True))
   start=time.monotonic()
   try:
    p=subprocess.run([binary,'--wam','examples/holbenchmark.metta'],capture_output=True,timeout=20,start_new_session=True)
    print(pair,role,round(time.monotonic()-start,3),p.returncode,repr(p.stdout),repr(p.stderr[:150]),flush=True)
   except subprocess.TimeoutExpired:
    print(pair,role,'timeout20',flush=True)
  finally:
   for p in other:
    if p.poll() is None: os.killpg(p.pid,signal.SIGKILL)
   for p in other: p.wait()
