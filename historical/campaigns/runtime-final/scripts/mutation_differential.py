#!/usr/bin/env python3
import argparse,json,random,subprocess,time
from pathlib import Path
p=argparse.ArgumentParser();p.add_argument('--bin',type=Path,required=True);p.add_argument('--out',type=Path,required=True);a=p.parse_args();a.out.mkdir(parents=True,exist_ok=True);rng=random.Random(121026);ops=['insert','prepend','remove','range','rotate','clear','replace','add','put','erase','objInsert','objRotate','objClear','clone','iterArray','iterObject'];count=0;t=time.monotonic()
for seed in range(200):
 commands=[dict(op=rng.choice(ops),at=rng.randrange(-1,15),count=rng.randrange(0,8),key=rng.choice(['a','b','c','d','é','']),value=rng.choice([None,False,rng.randrange(-1000,1000),rng.random(),'abc',{'x':[1,2,3]},[{'a':1},None]])) for i in range(200)]
 f=a.out/'commands.json';f.write_text(json.dumps(commands,ensure_ascii=False));outputs=[]
 for lane in ['mutation-oracle','mutation']:
  q=subprocess.run([a.bin/lane,f],capture_output=True,timeout=20);assert q.returncode==0,(seed,lane,q.returncode,q.stderr[:2000]);outputs.append(q.stdout.splitlines())
 if outputs[0]!=outputs[1]:
  (a.out/'failure.json').write_text(json.dumps(commands,indent=2));bad=[(i,x.decode(),y.decode()) for i,(x,y) in enumerate(zip(*outputs)) if x!=y];raise AssertionError((seed,bad[:3]))
 count+=len(commands)
result=dict(status='PASS',programs=200,operations=count,seed=121026,seconds=time.monotonic()-t);(a.out/'results.json').write_text(json.dumps(result,indent=2));print(json.dumps(result))
