#!/usr/bin/env python3
import argparse,json,subprocess
from pathlib import Path
p=argparse.ArgumentParser();p.add_argument('--bin',type=Path,required=True);p.add_argument('--input',type=Path,required=True);p.add_argument('--out',type=Path,required=True);a=p.parse_args();rows=[]
for flags in [8,134217736]+[8+268435456*i for i in range(1,16)]:
 outputs=[]
 for lane in ['numeric-oracle','numeric']:
  q=subprocess.run([a.bin/lane,a.input,str(flags)],capture_output=True,timeout=120);assert q.returncode==0,(lane,flags,q.stderr[:300]);outputs.append(q.stdout.splitlines())
 assert outputs[0]==outputs[1],(flags,[(i,x,y) for i,(x,y) in enumerate(zip(*outputs)) if x!=y][:5]);rows.append(dict(flags=flags,cases=len(outputs[0]),status='PASS'))
a.out.write_text(json.dumps(dict(status='PASS',rows=rows),indent=2))
