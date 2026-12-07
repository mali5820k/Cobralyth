#!/usr/bin/env python3
"""Coherent-batch optimizer and existing release validation; retain summaries."""
import argparse,json,os,subprocess,time
from pathlib import Path
p=argparse.ArgumentParser();p.add_argument('--compiler',type=Path,required=True);p.add_argument('--zig',type=Path,required=True);p.add_argument('--out',type=Path,required=True);a=p.parse_args();r=Path(__file__).resolve().parents[2];out=a.out.resolve();out.mkdir(parents=True,exist_ok=True);rows=[]
commands=[('focused','optimizer/scripts/focused.py',[]),('focused-disabled','optimizer/scripts/focused.py',['--disabled']),('character','optimizer/scripts/character_checks.py',[]),('heap','optimizer/scripts/check_heap.py',[]),('return-focused','rvo/scripts/focused.py',[]),('return-heap','rvo/scripts/check_heap.py',[]),('release','release/validate.py',[]),('ecosystem','rvo/scripts/validate_extra.py',[])]
for name,script,extra in commands:
 start=time.monotonic();d=out/name
 with (out/(name+'.log')).open('w') as log:subprocess.run(['python3',r/script,'--compiler',a.compiler.resolve(),'--zig',a.zig.resolve(),'--out',d,*extra],cwd=r,env=os.environ,stdout=log,stderr=subprocess.STDOUT,check=True,timeout=1800)
 result=r/'release/results/validation.json' if name=='release' else d/'results.json';data=json.loads(result.read_text());assert (all(x['status']=='PASS' for x in data) if isinstance(data,list) else data['status']=='PASS'),(name,data)
 (r/'optimizer/results'/('validation-'+name+'.json')).write_text(json.dumps(data,indent=2));rows.append({'gate':name,'status':'PASS','seconds':time.monotonic()-start});print(name,'PASS',flush=True)
 (r/'optimizer/results/validation.json').write_text(json.dumps({'status':'RUNNING','rows':rows},indent=2))
(r/'optimizer/results/validation.json').write_text(json.dumps({'status':'PASS','rows':rows},indent=2))
