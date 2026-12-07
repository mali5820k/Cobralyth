#!/usr/bin/env python3
"""Compile a small source with an OG-hosted compiler and require zero live state.
Unlike Core self-test and fixed-generator target equivalence, this executes compilation.
"""
import argparse,hashlib,json,os,re,resource,subprocess,time
from pathlib import Path
ROOT=Path(__file__).resolve().parents[3]
p=argparse.ArgumentParser();p.add_argument('--compiler',type=Path,required=True);p.add_argument('--zig',type=Path,required=True);p.add_argument('--work',type=Path,required=True);p.add_argument('--timeout',type=int,default=300);p.add_argument('--source',type=Path,default=ROOT/'og/closure/tests/borrowed_projection.clyth');a=p.parse_args()
a.work.mkdir(parents=True,exist_ok=True)
env=dict(os.environ,CLYTH_HOME=str(ROOT),CLYTH_DISTRIBUTION_ROOT=str(ROOT),CLYTH_OWNERSHIP_MODE='og',CLYTH_OG_AUDIT='1',CLYTH_CORE_IR='1',CLYTH_PRODUCTION_LTO='off',CLYTH_ZIG=str(a.zig.resolve()),CLYTH_PROFILE_PIPELINE='1')
for key,name in [('CLYTH_ZIG_CC','zig-c.sh'),('CLYTH_ZIG_CXX','zig-c++.sh'),('CLYTH_ZIG_AR','zig-ar.sh')]:env[key]=str(ROOT/'scripts'/name)
def limit():resource.setrlimit(resource.RLIMIT_AS,(3*1024**3,3*1024**3))
t=time.monotonic();log=a.work/'compiler.log'
with log.open('w') as f:
 try:q=subprocess.run([str(a.compiler.resolve()),'build',str(a.source.resolve()),'--mecc=true','--emit-llvm-ir','-o',str((a.work/'output.ll').resolve())],cwd=ROOT,env=env,stdout=f,stderr=subprocess.STDOUT,timeout=a.timeout,preexec_fn=limit);code=q.returncode
 except subprocess.TimeoutExpired:code=124
text=log.read_text();matches=re.findall(r'OG_AUDIT (\{[^\n]+\})',text);audit=json.loads(matches[-1]) if matches else None
result=dict(scope='Actual OG-hosted compiler compilation; not full self-host convergence',compilerSha256=hashlib.sha256(a.compiler.read_bytes()).hexdigest(),code=code,seconds=time.monotonic()-t,audit=audit,status='PASS' if code==0 and audit and all(audit[k]==0 for k in ['liveEntities','liveRegions','dynamicGuards']) else 'FAIL')
(a.work/'result.json').write_text(json.dumps(result,indent=2)+'\n');print(json.dumps(result,indent=2));raise SystemExit(result['status']!='PASS')
