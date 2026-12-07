#!/usr/bin/env python3
import argparse,hashlib,json,os,random,signal,socket,statistics,subprocess,time
from pathlib import Path
p=argparse.ArgumentParser();p.add_argument('--server',type=Path,required=True);p.add_argument('--candidate',type=Path);p.add_argument('--client',type=Path,required=True);p.add_argument('--out',type=Path,required=True);p.add_argument('--requests',type=int,default=30000);p.add_argument('--reps',type=int,default=5);p.add_argument('--cores',type=int,default=1);p.add_argument('--workers',type=int,default=4);p.add_argument('--cases',nargs='*');p.add_argument('--profile',action='store_true');a=p.parse_args();a.out.mkdir(parents=True,exist_ok=True)
cpus=sorted(os.sched_getaffinity(0));server_cpus=cpus[:a.cores];client_cpus=cpus[max(4,a.cores):max(4,a.cores)+2]
cases={'accept':('@accept','','GET',''),'empty':('/empty','','GET',''),'plaintext':('/plaintext','Hello, World!','GET',''),'static-json':('/static-json','{"message":"Hello, World!"}','GET',''),'json':('/json','{"message":"Hello, World!"}','GET',''),'static-route':('/route/42','Hello, World!','GET',''),'parameter':('/param/42','42','GET',''),'headers':('/headers','probe','GET',''),'body':('/body','body','POST','body'),'parse':('/parse','ok','POST','{"hello":[1,true,"world"]}'),'roundtrip':('/roundtrip','{"hello":[1,true,"world"]}','POST','{"hello":[1,true,"world"]}'),'handler':('/handler/42','42:probe:body','POST','body')}
lanes={'baseline':a.server.resolve()}
if a.candidate:lanes['candidate']=a.candidate.resolve()
hashes={k:hashlib.sha256(v.read_bytes()).hexdigest() for k,v in lanes.items()};rows=[];summary=[]
for case in a.cases or cases:
 route,expected,method,body=cases[case]
 for rep in range(a.reps):
  order=list(lanes);random.Random(rep+913).shuffle(order)
  for lane in order:
   with socket.socket() as s:s.bind(('127.0.0.1',0));port=s.getsockname()[1]
   proc=subprocess.Popen([lanes[lane],str(port),str(a.workers),'accept' if case=='accept' else 'http'],stdout=subprocess.DEVNULL,stderr=subprocess.PIPE,preexec_fn=lambda:os.sched_setaffinity(0,server_cpus))
   try:
    deadline=time.monotonic()+10
    while True:
     assert proc.poll() is None,'server exited'
     try:
      with socket.create_connection(('127.0.0.1',port),.1):pass
      break
     except OSError:
      if time.monotonic()>deadline:raise
      time.sleep(.01)
    cmd=['taskset','-c',','.join(map(str,client_cpus)),str(a.client.resolve()),str(port),'4','1000',route,'0',expected,method,body]
    subprocess.run(cmd,capture_output=True,check=True,timeout=30);cmd[6]=str(a.requests)
    q=subprocess.run(cmd,capture_output=True,check=True,timeout=90);row=json.loads(q.stdout);row.update(case=case,lane=lane,rep=rep)
    proc.send_signal(signal.SIGTERM)
    deadline=time.monotonic()+10
    while True:
     pid,status,usage=os.wait4(proc.pid,os.WNOHANG)
     if pid:break
     if time.monotonic()>deadline:raise TimeoutError('server shutdown')
     time.sleep(.01)
    proc.returncode=os.waitstatus_to_exitcode(status);assert proc.returncode==0
    row.update(server_cpu_seconds_including_startup_warmup_shutdown=usage.ru_utime+usage.ru_stime,server_user_seconds=usage.ru_utime,server_system_seconds=usage.ru_stime,peak_rss_kib=usage.ru_maxrss)
   finally:
    if proc.poll() is None:proc.kill();proc.wait()
    err=proc.communicate()[1].decode()
   if a.profile:(a.out/(case+'-'+lane+'-'+str(rep)+'.txt')).write_text(err)
   else:assert not err,err
   rows.append(row);print(case,lane,rep,round(row['rps']),flush=True)
  (a.out/'results.json').write_text(json.dumps(dict(status='RUNNING',samples=rows),indent=2))
 for lane in lanes:
  xs=[r['rps'] for r in rows if r['case']==case and r['lane']==lane];summary.append(dict(case=case,lane=lane,median_rps=statistics.median(xs),min_rps=min(xs),max_rps=max(xs)))
for k,v in lanes.items():assert hashlib.sha256(v.read_bytes()).hexdigest()==hashes[k]
(a.out/'results.json').write_text(json.dumps(dict(status='PASS',server_cpus=server_cpus,client_cpus=client_cpus,workers=a.workers,clients=4,requests=a.requests,warmup=1000,repetitions=a.reps,binary_sha256=hashes,summary=summary,samples=rows,method='Same native framework handlers, one pinned server CPU by default, disjoint client CPUs, identical validated response bytes, HTTP/1.1 keep-alive with existing 100-request cap; accept is a separate transport-floor control.'),indent=2))
