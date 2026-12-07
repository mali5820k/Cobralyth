#!/usr/bin/env python3
"""Compile-only bridge/fallback comparison; deliberately sends no requests."""
import argparse, hashlib, json, os, re, subprocess
from pathlib import Path
p=argparse.ArgumentParser();p.add_argument('--compiler',type=Path,required=True);p.add_argument('--zig',type=Path,required=True);p.add_argument('--work',type=Path,required=True);a=p.parse_args()
root=Path(__file__).resolve().parents[2];work=a.work.resolve();work.mkdir(parents=True,exist_ok=True)
source=work/'h2diag.clyth';source.write_text('import h2o_clyth\nint32 main(){return 0}\n')
env=dict(os.environ,CLYTH_HOME=str(root),CLYTH_DISTRIBUTION_ROOT=str(root),CLYTH_ZIG=str(a.zig.resolve()),CLYTH_CORE_IR='1',CLYTH_PRODUCTION_LTO='off',CLYTH_CORE_IR_STATS='1',CLYTH_KEEP_TEMP='1',CLYTH_CORE_DEFERRED_SLOT='H2Socket.writeBatch',CLYTH_CORE_DEFERRED_LINEAGE='h2LoopRunPending')
for k,n in [('CLYTH_ZIG_CC','zig-c.sh'),('CLYTH_ZIG_CXX','zig-c++.sh'),('CLYTH_ZIG_AR','zig-ar.sh')]:env[k]=str(root/'scripts'/n)
rows={}
for lane,enabled in [('fallback','0'),('bridge','1')]:
 output=work/lane;q=subprocess.run([str(a.compiler.resolve()),'build',str(source),'--mecc=true','-j4','-o',str(output)],cwd=root,env=dict(env,CLYTH_CORE_DEFERRED_ELISION=enabled),capture_output=True,text=True,timeout=1200)
 log=q.stdout+q.stderr;(work/(lane+'.log')).write_text(log);assert q.returncode==0,log[-6000:]
 temp=Path(re.findall(r'temporary build directory: (.+)',log)[-1]);units={f.name:hashlib.sha256(f.read_bytes()).hexdigest() for f in sorted(temp.glob('*.ll')) if not f.name.endswith('.native.ll')};assert units
 stripped=work/(lane+'-stripped');subprocess.run(['objcopy','--strip-debug',str(output),str(stripped)],check=True)
 rows[lane]={'units':units,'strippedSha256':hashlib.sha256(stripped.read_bytes()).hexdigest(),'certificate':re.findall(r'CLYTH_DEFERRED_CERTIFICATE[^\n]*',log),'plans':re.findall(r'CLYTH_CORE_DEFERRED_FUNCTION_PLAN[^\n]*',log),'unknownFunctions':re.findall(r'CLYTH_DEFERRED_FUNCTION[^\n]*unknown=1[^\n]*',log)}
before=rows['fallback']['units'];after=rows['bridge']['units'];changed=[f for f in sorted(set(before)|set(after)) if before.get(f)!=after.get(f)]
result={'status':'PASS','compilerSha256':hashlib.sha256(a.compiler.read_bytes()).hexdigest(),'unitCount':len(after),'changedUnits':changed,'sameStrippedExecutable':rows['fallback']['strippedSha256']==rows['bridge']['strippedSha256'],'benchmarkRun':False,'lanes':rows}
(work/'h2-codegen.json').write_text(json.dumps(result,indent=2));print(json.dumps({k:v for k,v in result.items() if k!='lanes'},indent=2))
