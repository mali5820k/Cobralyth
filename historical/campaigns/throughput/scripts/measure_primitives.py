#!/usr/bin/env python3
"""Pinned, interleaved existing exact-storage primitive probes; no compilation."""
import argparse,hashlib,json,os,random,statistics,subprocess
from pathlib import Path
p=argparse.ArgumentParser()
for n in ['baseline','candidate','out']:p.add_argument('--'+n,type=Path,required=True)
p.add_argument('--reps',type=int,default=25);p.add_argument('--rounds',type=int,default=512);a=p.parse_args();a.out.mkdir(parents=True,exist_ok=True)
cpu=min(os.sched_getaffinity(0));rows=[];summary=[];hashes={}
for family in ['map','set']:
 lanes={kind+'-'+name:(root/family/'program',lane) for kind,root in [('baseline',a.baseline),('candidate',a.candidate)] for lane,name in enumerate(['C','raw','API'])}
 for name,(binary,lane) in lanes.items():hashes[family+'-'+name]=hashlib.sha256(binary.read_bytes()).hexdigest()
 for miss in [0,1]:
  expected=(0 if miss else (3*1024*1023//2+1024 if family=='map' else 1024))*a.rounds
  for rep in range(a.reps+1):
   order=list(lanes);random.Random(rep+643).shuffle(order)
   for name in order:
    binary,lane=lanes[name]
    q=subprocess.run(['taskset','-c',str(cpu),binary,str(lane),str(miss),str(a.rounds)],capture_output=True,text=True,check=True)
    elapsed,count,checksum,length,capacity=map(int,q.stdout.strip().split(','));assert checksum==expected and length==1024
    if rep:rows.append(dict(family=family,operation='miss' if miss else 'hit',lane=name,ns_per_op=elapsed/count,rep=rep,length=length,capacity=capacity))
  for lane in lanes:
   xs=[x['ns_per_op'] for x in rows if x['family']==family and x['operation']==('miss' if miss else 'hit') and x['lane']==lane]
   summary.append(dict(family=family,operation='miss' if miss else 'hit',lane=lane,median_ns=statistics.median(xs),min_ns=min(xs),max_ns=max(xs)))
  print(family,'miss' if miss else 'hit',[(x['lane'],round(x['median_ns'],3)) for x in summary[-6:]],flush=True)
 for name,(binary,lane) in lanes.items():assert hashlib.sha256(binary.read_bytes()).hexdigest()==hashes[family+'-'+name]
(a.out/'results.json').write_text(json.dumps(dict(status='PASS',cpu=cpu,repetitions=a.reps,rounds=a.rounds,binary_sha256=hashes,summary=summary,samples=rows,method='Exact live packed representation and identical prepopulation; original C/raw/API oracle, frozen binaries, no concurrent timed work. Null failure paths retain language exception semantics.'),indent=2))
