#!/usr/bin/env python3
"""Runtime and generated-CFG oracles for exception throughput optimizations."""
import argparse, hashlib, json, os, re, subprocess
from pathlib import Path

p=argparse.ArgumentParser()
p.add_argument('--compiler',type=Path,required=True)
p.add_argument('--baseline',type=Path)
p.add_argument('--zig',type=Path,required=True)
p.add_argument('--out',type=Path,required=True)
a=p.parse_args();r=Path(__file__).resolve().parents[2];o=a.out.resolve();o.mkdir(parents=True,exist_ok=True)
env=dict(os.environ,CLYTH_HOME=str(r),CLYTH_DISTRIBUTION_ROOT=str(r),CLYTH_ZIG=str(a.zig.resolve()),CLYTH_CORE_IR='1',CLYTH_PRODUCTION_LTO='off',CLYTH_KEEP_TEMP='1')
lanes={'candidate':a.compiler}
if a.baseline:lanes['baseline']=a.baseline
rows=[]
for lane,compiler in lanes.items():
 subprocess.run([compiler.resolve(),'--core-ir-self-test'],env=env,check=True)
 for name in ['nothrow','cleanup_states','constructor_effects','cleanup_phi','cleanup_scope_suffix']:
  binary=o/(lane+'-'+name)
  q=subprocess.run([compiler.resolve(),'build',r/'throughput/tests'/(name+'.clyth'),'--mecc=true','-j4','-o',binary],env=env,cwd=r,capture_output=True,text=True,check=True)
  (o/(binary.name+'.log')).write_text(q.stdout+q.stderr)
  result=subprocess.run([binary],capture_output=True,text=True,timeout=30)
  assert result.returncode==0,(lane,name,result.returncode,result.stdout,result.stderr)
  d=Path(re.findall(r'temporary build directory: (.+)',q.stdout+q.stderr)[-1])
  text='\n'.join(f.read_text() for f in sorted(d.glob('unit-*.ll')))
  functions={re.search(r'@([^ (]+)',f.splitlines()[0])[1]:f for f in re.findall(r'^define .*?^}',text,re.M|re.S)}
  row={'lane':lane,'test':name,'status':'PASS','exit':0,'binary_sha256':hashlib.sha256(binary.read_bytes()).hexdigest()}
  if name=='nothrow':
   row['pending_loads']={n:functions[n].count('load ptr, ptr @clyth_exception_pending') for n in ['pureOuter','guardedOuter','mayRaiseOuter','foreignOuter']}
   if lane=='candidate':
    assert row['pending_loads']['pureOuter']==row['pending_loads']['guardedOuter']==0,row
    assert row['pending_loads']['mayRaiseOuter']>0 and row['pending_loads']['foreignOuter']>0,row
  if name in ['cleanup_phi','cleanup_scope_suffix']:
   body=functions['run'];row['shared_pointer_phis']=sum('= phi ptr' in line and line.count('[')>1 for line in body.splitlines())
   row['transfer_blocks']=len(re.findall(r'^exception.transfer',body,re.M))
   if lane=='candidate' and name=='cleanup_scope_suffix':assert row['shared_pointer_phis']>0,row
  rows.append(row);print(json.dumps(row),flush=True)
(o/'results.json').write_text(json.dumps({'status':'PASS','cases':rows},indent=2))
