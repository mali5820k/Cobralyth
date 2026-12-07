#!/usr/bin/env python3
"""Bounded same-session paired pipelined HTTP/2 comparison. No C-parity claim."""
import argparse,json,os,socket,statistics,subprocess,time
from pathlib import Path
from h2_client import Client,frame,headers
p=argparse.ArgumentParser();p.add_argument('--control',type=Path,required=True);p.add_argument('--experiment',type=Path,required=True);p.add_argument('--work',type=Path,required=True);a=p.parse_args();a.work.mkdir(parents=True,exist_ok=True);cpus=sorted(os.sched_getaffinity(0));os.sched_setaffinity(0,{cpus[-1]});rows=[]
for trial in range(5):
 for lane in (['control','experiment'] if trial%2==0 else ['experiment','control']):
  exe=getattr(a,lane);s=socket.socket();s.bind(('127.0.0.1',0));port=s.getsockname()[1];s.close();log=a.work/(lane+'-'+str(trial)+'.log')
  with log.open('w') as f:
   proc=subprocess.Popen(['taskset','-c',str(cpus[0]),str(exe.resolve()),str(port)],stdout=f,stderr=subprocess.STDOUT)
   try:
    for _ in range(200):
     if proc.poll()!=None:raise RuntimeError(log.read_text())
     try:c=Client(port);break
     except OSError:time.sleep(.01)
    else:raise RuntimeError('not ready')
    c.request();total=480;start=time.monotonic()
    for offset in range(0,total,16):
     streams=list(range(c.next_stream,c.next_stream+32,2));c.next_stream+=32;c.socket.sendall(b''.join(frame(1,5,i,headers()) for i in streams));bodies={i:b'' for i in streams};done=set()
     while len(done)!=len(streams):
      h=c.read(9);n=int.from_bytes(h[:3],'big');kind=h[3];flags=h[4];sid=int.from_bytes(h[5:9],'big')&0x7fffffff;data=c.read(n)
      if kind==4 and not flags&1:c.socket.sendall(frame(4,1,0))
      if kind in (3,7):raise RuntimeError('HTTP/2 error '+data.hex())
      if sid in bodies:
       if kind==0:bodies[sid]+=data
       if kind in (0,1) and flags&1:done.add(sid)
     assert all(x==b'Hello, World!' for x in bodies.values())
    seconds=time.monotonic()-start;c.close();proc.terminate();rc=proc.wait(timeout=10);assert rc==0,(rc,log.read_text());rows.append(dict(lane=lane,trial=trial,requests=total,seconds=seconds,reqsPerSecond=total/seconds))
   finally:
    if proc.poll() is None:proc.kill();proc.wait()
summary={}
for lane in ['control','experiment']:
 values=[r['reqsPerSecond'] for r in rows if r['lane']==lane];summary[lane]=dict(median=statistics.median(values),minimum=min(values),maximum=max(values))
result=dict(status='PASS',method='Five interleaved pairs, 480 requests per process, warmup1, pipeline16, one connection, HTTP/2 prior knowledge plaintext, pinned CPUs. Short bounded diagnostic required by debug quarantine capacity. Not production C parity or long-duration saturation.',serverCpu=cpus[0],clientCpu=cpus[-1],rows=rows,summary=summary);(a.work/'throughput.json').write_text(json.dumps(result,indent=2));print(json.dumps(summary,indent=2))
