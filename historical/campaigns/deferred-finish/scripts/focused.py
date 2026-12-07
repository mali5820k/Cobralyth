#!/usr/bin/env python3
import argparse,hashlib,json,os,subprocess,time
from pathlib import Path
p=argparse.ArgumentParser();p.add_argument('--compiler',type=Path,required=True);p.add_argument('--zig',type=Path,required=True);p.add_argument('--work',type=Path,required=True);a=p.parse_args();root=Path(__file__).resolve().parents[2];work=a.work.resolve();work.mkdir(parents=True,exist_ok=True)
env=dict(os.environ,CLYTH_HOME=str(root),CLYTH_DISTRIBUTION_ROOT=str(root),CLYTH_ZIG=str(a.zig.resolve()),CLYTH_CORE_IR='1',CLYTH_PRODUCTION_LTO='off')
rows=[]
for case in sorted((root/'deferred-finish/tests').glob('*.clyth')):
 exe=work/case.stem;start=time.monotonic();compile_only=case.stem.startswith('generation_foreign_')
 if compile_only:exe=exe.with_suffix('.ll')
 q=subprocess.run([str(a.compiler.resolve()),'build',str(case),'--mecc=true','-j4','-o',str(exe)]+(['--emit-llvm-ir'] if compile_only else []),cwd=root,env=env,capture_output=True,text=True,timeout=240)
 (work/(case.stem+'.log')).write_text(q.stdout+q.stderr)
 assert q.returncode==0,(case.name,q.returncode,q.stderr[-4000:])
 if not compile_only:
  q=subprocess.run([str(exe)],capture_output=True,text=True,timeout=60)
  assert q.returncode==0,(case.name,q.returncode,q.stdout,q.stderr)
 rows.append({'case':case.name,'status':'PASS','seconds':time.monotonic()-start});print(case.name,'PASS',flush=True)
result={'status':'PASS','compilerSha256':hashlib.sha256(a.compiler.read_bytes()).hexdigest(),'cases':rows,'note':'Correctness under production policy; no claim that these generations elide estates.'}
(root/'deferred-finish/results/focused.json').write_text(json.dumps(result,indent=2))
