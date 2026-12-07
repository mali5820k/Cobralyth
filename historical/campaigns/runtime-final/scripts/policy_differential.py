#!/usr/bin/env python3
import argparse,json,random,subprocess,time
from pathlib import Path
from heap_baseline import json_global_heap_only
p=argparse.ArgumentParser();p.add_argument('--bin',type=Path,required=True);p.add_argument('--out',type=Path,required=True);a=p.parse_args();a.out.mkdir(parents=True,exist_ok=True);rng=random.Random(121031);count=0;start=time.monotonic()
for case in range(50):
 rows=[];active={}
 for _ in range(400):
  slot=rng.randrange(32)
  if slot in active:
   if rng.randrange(3)==0:rows.append(f'F {slot} 0');del active[slot]
   else:n=active[slot]+rng.randrange(1,1500);active[slot]=n;rows.append(f'R {slot} {n}')
  else:n=rng.randrange(1,1500);active[slot]=n;rows.append(f'A {slot} {n}')
 f=a.out/'commands.txt';f.write_text('\n'.join(rows)+'\n')
 for mode in ['pool','dynamic']:
  outputs=[]
  for lane in ['policy-oracle','policy']:
   q=subprocess.run([a.bin/lane,mode,f],capture_output=True,timeout=30);assert q.returncode==0,(case,mode,lane,q.returncode,q.stderr[-1000:]);outputs.append(q.stdout)
   if lane=='policy':assert json_global_heap_only(q.stderr.decode()),q.stderr.decode()
  assert outputs[0]==outputs[1],(case,mode,'mismatch');count+=len(rows)
result=dict(status='PASS',programs=100,operations=count,seed=121031,seconds=time.monotonic()-start,scope='Fixed-pool exact allocation offsets/failure behavior, free-list coalescing, full-capacity recovery; dynamic allocator success/reuse/growth, payload preservation. Host OOM is not injected.')
(a.out/'results.json').write_text(json.dumps(result,indent=2));print(json.dumps(result))
