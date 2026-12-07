#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2022 Muhammad H. Ali (mali5820k)
# SPDX-License-Identifier: MIT
"""C load generator; disjoint CPU sets, frozen server binaries, interleaved trials."""
import argparse,hashlib,json,os,random,resource,signal,socket,subprocess,time
from pathlib import Path
p=argparse.ArgumentParser();p.add_argument('--server',type=Path,required=True);p.add_argument('--candidate',type=Path);p.add_argument('--candidate-label',default='candidate');p.add_argument('--client',type=Path,required=True);p.add_argument('--out',type=Path,required=True);p.add_argument('--requests',type=int,default=6000);p.add_argument('--reps',type=int,default=5);a=p.parse_args();cpus=sorted(os.sched_getaffinity(0));assert len(cpus)>=6
server_cpus=cpus[:4];client_cpus=cpus[4:6];lanes={'current':a.server.resolve()}
if a.candidate:lanes[a.candidate_label]=a.candidate.resolve()
rows=[]
for route in ['/plaintext','/json']:
 for close_each in [0,1]:
  for rep in range(a.reps):
   order=list(lanes);random.Random(rep+731).shuffle(order)
   for lane in order:
    with socket.socket() as s:s.bind(('127.0.0.1',0));port=s.getsockname()[1]
    before=resource.getrusage(resource.RUSAGE_CHILDREN);server=subprocess.Popen([lanes[lane],str(port),'4'],stdout=subprocess.DEVNULL,stderr=subprocess.PIPE,preexec_fn=lambda:os.sched_setaffinity(0,server_cpus));proc=None
    try:
     end=time.monotonic()+8
     while True:
      assert server.poll() is None,'server stopped'
      try:
       with socket.create_connection(('127.0.0.1',port),.1):pass
       break
      except OSError:
       if time.monotonic()>end:raise
       time.sleep(.005)
     for candidate in Path('/proc').iterdir():
      if not candidate.name.isdigit():continue
      try:
       if (candidate/'cmdline').read_bytes().split(b'\0')[:2]==[str(lanes[lane]).encode(),str(port).encode()]:proc=candidate;break
      except OSError:pass
     def cpu_ticks():
      if not proc:return None
      text=(proc/'stat').read_text();tail=text[text.rfind(')')+2:].split();return int(tail[11])+int(tail[12])
     ticks0=cpu_ticks();tick=time.monotonic();run=subprocess.run(['taskset','-c',','.join(map(str,client_cpus)),str(a.client.resolve()),str(port),'4',str(a.requests),route,str(close_each)],capture_output=True,timeout=90,check=True);wall=time.monotonic()-tick;ticks1=cpu_ticks();row=json.loads(run.stdout);row.update(lane=lane,route=route,close_each=bool(close_each),rep=rep,client_wall_seconds=wall)
     if ticks0 is not None:row['server_cpu_seconds']=(ticks1-ticks0)/os.sysconf('SC_CLK_TCK')
     if proc:
      for line in (proc/'status').read_text().splitlines():
       if line.startswith('VmHWM:'):row['server_peak_rss_kib']=int(line.split()[1])
       if line.startswith('VmRSS:'):row['server_rss_kib']=int(line.split()[1])
     server.send_signal(signal.SIGTERM);server.wait(timeout=8);assert server.returncode==0;rows.append(row);print(lane,route,close_each,rep,round(row['rps']),flush=True)
    finally:
     if server.poll() is None:server.kill();server.wait()
     stderr=server.communicate()[1];assert not stderr,stderr[-2000:]
result={'status':'PASS','samples':rows,'server_cpus':server_cpus,'client_cpus':client_cpus,'binary_sha256':{n:hashlib.sha256(p.read_bytes()).hexdigest() for n,p in lanes.items()},'warning':'Throughput is not proof of bounded memory or production readiness; consult the separate lifetime diagnostics for this exact server revision.'};a.out.write_text(json.dumps(result,indent=2))
