#!/usr/bin/env python3
"""Pinned same-source runtime regression controls with independent checksums."""
import argparse,hashlib,json,os,random,statistics,subprocess
from pathlib import Path
p=argparse.ArgumentParser();p.add_argument('--baseline',type=Path,required=True);p.add_argument('--candidate',type=Path,required=True);p.add_argument('--out',type=Path,required=True);p.add_argument('--reps',type=int,default=7);a=p.parse_args()
lanes={'baseline':a.baseline.resolve(),'candidate':a.candidate.resolve()};hashes={k:hashlib.sha256(v.read_bytes()).hexdigest() for k,v in lanes.items()};cpu=min(os.sched_getaffinity(0));rows=[];summary=[]
scalar=123
for _ in range(4000000):scalar=(scalar*13+7)%65521
text='abcdefghijklmnopqrstuvwxyz0123456789'*128
expected={'list':(4000000,4000000//128*sum(i*3+1 for i in range(128))),'scalar':(4000000,scalar),'string':(10000,sum(4096+text[i%16:i%16+4096].find('789abc') for i in range(10000))),'thread':(100,1400)}
for mode,want in expected.items():
 for rep in range(-1,a.reps):
  order=list(lanes);random.Random(rep+329).shuffle(order)
  for lane in order:
   q=subprocess.run(['taskset','-c',str(cpu),lanes[lane],mode],capture_output=True,text=True,check=True,timeout=120);elapsed,count,total=map(int,q.stdout.strip().split(','));assert (count,total)==want,(mode,lane,count,total,want)
   if rep>=0:rows.append(dict(mode=mode,lane=lane,rep=rep,ns_per_op=elapsed/count,checksum=total))
 for lane in lanes:
  values=[x['ns_per_op'] for x in rows if x['mode']==mode and x['lane']==lane];summary.append(dict(mode=mode,lane=lane,median_ns=statistics.median(values),min_ns=min(values),max_ns=max(values)))
 print(mode,summary[-2:],flush=True)
for lane,path in lanes.items():assert hashlib.sha256(path.read_bytes()).hexdigest()==hashes[lane]
a.out.parent.mkdir(parents=True,exist_ok=True);a.out.write_text(json.dumps(dict(status='PASS',cpu=cpu,repetitions=a.reps,binary_sha256=hashes,summary=summary,samples=rows,scope='Same source and module versions; compiler-only comparison. Thread case includes OS thread launch/join, managed publication and destruction; timings are diagnostic rather than a pure thread-scheduler cost.'),indent=2))
