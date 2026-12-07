#!/usr/bin/env python3
"""Build the current compiler with an explicitly supplied recovery generator.
No binaries, toolchain downloads, ownership overrides, or benchmark are included.
"""
import argparse,hashlib,json,os,resource,subprocess,time
from pathlib import Path
ROOT=Path(__file__).resolve().parents[3]
p=argparse.ArgumentParser();p.add_argument('--compiler',type=Path,required=True);p.add_argument('--zig',type=Path,required=True);p.add_argument('--mode',choices=['production','og'],required=True);p.add_argument('--output',type=Path,required=True);p.add_argument('--timeout',type=int,default=1800);a=p.parse_args()
a.output=a.output.resolve();a.output.parent.mkdir(parents=True,exist_ok=True)
env=dict(os.environ,CLYTH_HOME=str(ROOT),CLYTH_DISTRIBUTION_ROOT=str(ROOT),CLYTH_ZIG=str(a.zig.resolve()),CLYTH_CORE_IR='1',CLYTH_PRODUCTION_LTO='off',CLYTH_KEEP_TEMP='1',CLYTH_OWNERSHIP_MODE=a.mode,CLYTH_PROFILE_PIPELINE='1')
for key,name in [('CLYTH_ZIG_CC','zig-c.sh'),('CLYTH_ZIG_CXX','zig-c++.sh'),('CLYTH_ZIG_AR','zig-ar.sh')]:env[key]=str(ROOT/'scripts'/name)
started=time.monotonic();code=124
with a.output.with_suffix('.log').open('w') as stream:
 try:code=subprocess.run([str(a.compiler.resolve()),'build',str(ROOT/'compiler/clyth/bootstrap-v1/cmd/clyth/main.clyth'),'--mecc=true','-j4','-o',str(a.output)],cwd=ROOT,env=env,stdout=stream,stderr=subprocess.STDOUT,timeout=a.timeout).returncode
 except subprocess.TimeoutExpired:pass
result={'code':code,'seconds':time.monotonic()-started,'mode':a.mode,'inputCompilerSha256':hashlib.sha256(a.compiler.read_bytes()).hexdigest(),'maximumChildRSSKiB':resource.getrusage(resource.RUSAGE_CHILDREN).ru_maxrss,'scope':'Build only; not shutdown/convergence certification'}
a.output.with_suffix('.json').write_text(json.dumps(result,indent=2)+'\n');print(json.dumps(result));raise SystemExit(code)
