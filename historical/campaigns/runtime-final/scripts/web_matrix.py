#!/usr/bin/env python3
"""One worker/CPU: workload and concurrency diagnostic, validated response bytes."""
import argparse,hashlib,json,os,signal,socket,subprocess,time
from pathlib import Path
p=argparse.ArgumentParser();p.add_argument('--server',type=Path,required=True);p.add_argument('--client',type=Path,required=True);p.add_argument('--out',type=Path,required=True);p.add_argument('--requests',type=int,default=12000);p.add_argument('--reps',type=int,default=3);a=p.parse_args();cpus=sorted(os.sched_getaffinity(0));rows=[];exe=a.server.resolve();digest=hashlib.sha256(exe.read_bytes()).hexdigest()
cases=[]
for clients in [1,2,4,8,16,32,64,128]:
 for label,route,expect in [('plaintext','/plaintext','Hello, World!'),('json','/json','{"message":"Hello, World!"}')]:cases.append((label,clients,route,expect,'GET',''))
for size in [0,64,4096]:cases.append(('body-'+str(size),4,'/body','x'*size,'POST','x'*size))
cases += [('static-route',4,'/route/42','Hello, World!','GET',''),('parameter',4,'/param/42','42','GET',''),('parse',4,'/parse','ok','POST','{"a":[1,true,"hello"]}'),('roundtrip',4,'/roundtrip','{"a":[1,true,"hello"]}','POST','{"a":[1,true,"hello"]}')]
for label,clients,route,expect,method,body in cases:
 for rep in range(a.reps):
  with socket.socket() as s:s.bind(('127.0.0.1',0));port=s.getsockname()[1]
  server=subprocess.Popen([exe,str(port),'1'],stdout=subprocess.DEVNULL,stderr=subprocess.PIPE,preexec_fn=lambda:os.sched_setaffinity(0,[cpus[0]]))
  try:
   for _ in range(1000):
    assert server.poll() is None
    try:
     with socket.create_connection(('127.0.0.1',port),.1):pass
     break
    except OSError:time.sleep(.01)
   cmd=['taskset','-c',','.join(map(str,cpus[4:6])),a.client.resolve(),str(port),str(clients),'1024',route,'0',expect,method,body]
   subprocess.run(cmd,capture_output=True,check=True,timeout=30);cmd[6]=str(a.requests)
   q=subprocess.run(cmd,capture_output=True,check=True,timeout=60);row=json.loads(q.stdout)
   server.send_signal(signal.SIGTERM);deadline=time.monotonic()+10
   while True:
    pid,status,usage=os.wait4(server.pid,os.WNOHANG)
    if pid:break
    if time.monotonic()>deadline:raise TimeoutError('shutdown')
    time.sleep(.01)
   server.returncode=os.waitstatus_to_exitcode(status);assert server.returncode==0;assert not server.communicate()[1]
   row.update(case=label,clients=clients,rep=rep,body_bytes=len(body),server_cpu_seconds=usage.ru_utime+usage.ru_stime,peak_rss_kib=usage.ru_maxrss);rows.append(row);print(label,clients,rep,round(row['rps']),flush=True)
  finally:
   if server.poll() is None:server.kill();server.wait()
  a.out.parent.mkdir(parents=True,exist_ok=True);a.out.write_text(json.dumps(dict(status='RUNNING',samples=rows),indent=2))
assert hashlib.sha256(exe.read_bytes()).hexdigest()==digest
a.out.write_text(json.dumps(dict(status='PASS',server_sha256=digest,workers=1,server_cpu=cpus[0],client_cpus=cpus[4:6],requests=a.requests,warmup=1024,repetitions=a.reps,samples=rows,scope='Diagnostic matrix; latency is client-observed including waiting. Server CPU/RSS includes warmup/startup/shutdown. Not an event-loop claim. Long/multi-parameter route sweep remains deferred.'),indent=2))
