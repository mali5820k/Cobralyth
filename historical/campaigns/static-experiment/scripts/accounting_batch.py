#!/usr/bin/env python3
"""One bounded same-session slope batch. Diagnostic, not saturation throughput."""
import argparse,json,os,re,socket,subprocess,time
from pathlib import Path
from h2_client import Client
p=argparse.ArgumentParser();p.add_argument('--control',type=Path,required=True);p.add_argument('--experiment',type=Path,required=True);p.add_argument('--work',type=Path,required=True);a=p.parse_args();a.work.mkdir(parents=True,exist_ok=True)
cpus=sorted(os.sched_getaffinity(0));server_cpu=cpus[0];os.sched_setaffinity(0,{cpus[-1]});rows=[]
for n in (100,200):
 for lane,exe in [('control',a.control),('experiment',a.experiment)]:
  s=socket.socket();s.bind(('127.0.0.1',0));port=s.getsockname()[1];s.close();log=a.work/(lane+'-'+str(n)+'.log')
  with log.open('w') as f:
   proc=subprocess.Popen(['taskset','-c',str(server_cpu),str(exe.resolve()),str(port)],stdout=f,stderr=subprocess.STDOUT)
   try:
    for _ in range(200):
     if proc.poll() is not None:raise RuntimeError('server exited '+log.read_text())
     try:c=Client(port);break
     except OSError:time.sleep(.01)
    else:raise RuntimeError('not ready')
    started=time.monotonic()
    for _ in range(n):c.request()
    seconds=time.monotonic()-started;c.close();proc.terminate();rc=proc.wait(timeout=10)
    assert rc==0,(lane,rc,log.read_text())
   finally:
    if proc.poll() is None:proc.kill();proc.wait()
  text=log.read_text();counts={}
  for tag in ['ALLOC_AUDIT','PATTERN_AUDIT','ESTATE_AUDIT','PARAMETER_AUDIT']:
   m=re.search(tag+r' (\{[^\n]+\})',text);assert m,(tag,text);counts[tag]=json.loads(m[1])
  m=re.search(r'STATIC_TRANSPORT ([^\n]+)',text)
  counts['STATIC_TRANSPORT']={k:int(v) for k,v in re.findall(r'(\w+)=(\d+)',m[1])} if m else dict(created=0,destroyed=0,promoted=0,moves=0,reads=0,live=0)
  rows.append(dict(lane=lane,requests=n,seconds=seconds,diagnosticSequentialReqsPerSecond=n/seconds,counts=counts));print(lane,n,counts,flush=True)
summary={}
for lane in ['control','experiment']:
 x,y=[r for r in rows if r['lane']==lane];d=lambda tag,key:(y['counts'][tag][key]-x['counts'][tag][key])/100
 summary[lane]={'allocationsPerRequest':d('ALLOC_AUDIT','allocations'),'managedAdoptionsPerRequest':d('ESTATE_AUDIT','adopted'),'estateCreatesPerRequest':d('PATTERN_AUDIT','estateCreates'),'custodyAcquisitionsPerRequest':d('PATTERN_AUDIT','recordAcquisitions'),'parameterRootAttemptsPerRequest':d('PARAMETER_AUDIT','attempts'),'nonnullParameterRootsPerRequest':d('PARAMETER_AUDIT','nonnull'),'staticCreatedPerRequest':d('STATIC_TRANSPORT','created'),'staticMovesPerRequest':d('STATIC_TRANSPORT','moves'),'staticReadChecksPerRequest':d('STATIC_TRANSPORT','reads'),'promotionsPerRequest':d('STATIC_TRANSPORT','promoted'),'diagnosticSequentialReqsPerSecond':y['diagnosticSequentialReqsPerSecond']}
result=dict(status='PASS',serverCpu=server_cpu,clientCpu=cpus[-1],method='200-minus-100 request slope excludes startup; same compiler/source/payload; sequential HTTP/2 prior knowledge, plaintext, keepalive. Instrumented debug quarantine transport: not saturation or C-tier throughput.',summary=summary,rows=rows)
(a.work/'accounting.json').write_text(json.dumps(result,indent=2));print(json.dumps(summary,indent=2))
