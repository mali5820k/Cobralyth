#!/usr/bin/env python3
import argparse,json,os,signal,socket,subprocess,time,statistics,hashlib
from pathlib import Path
p=argparse.ArgumentParser();p.add_argument('--server',type=Path,required=True);p.add_argument('--candidate',type=Path);p.add_argument('--client',type=Path,required=True);p.add_argument('--out',type=Path,required=True);p.add_argument('--requests',type=int,default=10000);p.add_argument('--profile',action='store_true');p.add_argument('--reps',type=int,default=3);a=p.parse_args();a.out.mkdir(parents=True,exist_ok=True);cpus=sorted(os.sched_getaffinity(0));rows=[];lanes={'baseline':a.server.resolve()}
if a.candidate:lanes['candidate']=a.candidate.resolve()
for headers in [1,5,10,20,40]:
 for rep in range(a.reps):
  for name,exe in list(lanes.items())[::(1 if rep%2==0 else -1)]:
   with socket.socket() as s:s.bind(('127.0.0.1',0));port=s.getsockname()[1]
   server=subprocess.Popen([exe,str(port),'1'],stdout=subprocess.DEVNULL,stderr=subprocess.PIPE,preexec_fn=lambda:os.sched_setaffinity(0,[cpus[0]]))
   try:
    for _ in range(1000):
     assert server.poll() is None
     try:
      with socket.create_connection(('127.0.0.1',port),.1):pass
      break
     except OSError:time.sleep(.01)
    env=dict(os.environ,CLYTH_BENCH_HEADER_COUNT=str(headers));cmd=['taskset','-c',','.join(map(str,cpus[4:6])),a.client.resolve(),str(port),'4',str(a.requests),'/plaintext','0','Hello, World!','GET','']
    warm=cmd.copy();warm[6]='1000';subprocess.run(warm,env=env,capture_output=True,check=True,timeout=30)
    q=subprocess.run(cmd,env=env,capture_output=True,check=True,timeout=90);result=json.loads(q.stdout);result.update(headers=headers,lane=name,rep=rep);rows.append(result)
    server.send_signal(signal.SIGTERM);_,stderr=server.communicate(timeout=10);assert server.returncode==0
    if a.profile:(a.out/f'{headers}-{name}-{rep}.txt').write_bytes(stderr)
    else:assert not stderr,stderr
   finally:
    if server.poll() is None:server.kill();server.wait()
   print(headers,name,rep,round(result['rps']),flush=True)
summary=[dict(headers=h,lane=n,median_rps=statistics.median(x['rps'] for x in rows if x['headers']==h and x['lane']==n)) for h in [1,5,10,20,40] for n in lanes]
(a.out/'results.json').write_text(json.dumps(dict(status='PASS',workers=1,server_cpu=cpus[0],client_cpus=cpus[4:6],requests=a.requests,warmup=1000,clients=4,binary_sha256={n:hashlib.sha256(p.read_bytes()).hexdigest() for n,p in lanes.items()},samples=rows,summary=summary),indent=2))
