#!/usr/bin/env python3
"""One frozen-source clean build, optional nested phase timings and exact IR receipt."""
import argparse,hashlib,json,os,re,subprocess,time
from pathlib import Path
p=argparse.ArgumentParser();p.add_argument('--compiler',type=Path,required=True);p.add_argument('--zig',type=Path,required=True);p.add_argument('--out',type=Path,required=True);p.add_argument('--source',type=Path);p.add_argument('--jobs',type=int,default=4);p.add_argument('--profile',action='store_true');a=p.parse_args();r=(a.source or Path(__file__).resolve().parents[2]).resolve();o=a.out.resolve();o.mkdir(parents=True,exist_ok=False)
def sha(f):return hashlib.sha256(f.read_bytes()).hexdigest()
def inputs():return {str(f.relative_to(r)):sha(f) for d in ['compiler','module-src'] for f in sorted((r/d).rglob('*')) if f.is_file() and f.suffix in ['.clyth','.c','.h','.cpp']}
frozen=inputs();env=dict(os.environ,CLYTH_HOME=str(r),CLYTH_DISTRIBUTION_ROOT=str(r),CLYTH_ZIG=str(a.zig.resolve()),CLYTH_CORE_IR='1',CLYTH_PRODUCTION_LTO='off',CLYTH_KEEP_TEMP='1',CLYTH_PROFILE_PIPELINE='1' if a.profile else '0')
runner=o/'resource-run';subprocess.run([r/'scripts/zig-c.sh',r/'ecosystem/tests/resource_run.c','-o',runner],env=env,check=True,capture_output=True)
start=time.monotonic()
with (o/'build.log').open('w') as log:q=subprocess.run([runner,a.compiler.resolve(),'build',r/'compiler/clyth/bootstrap-v1/cmd/clyth/main.clyth','--mecc=true','-j'+str(a.jobs),'-o',o/'compiler'],cwd=r,env=env,stdout=log,stderr=subprocess.STDOUT)
elapsed=time.monotonic()-start
assert q.returncode==0,(q.returncode,str(o/'build.log'));assert inputs()==frozen,'source changed during measurement'
log=(o/'build.log').read_text();d=Path(re.findall(r'temporary build directory: (.+)',log)[-1]);subprocess.run(['python3',Path(__file__).with_name('footprint.py'),d,'--log',o/'build.log','--out',o/'footprint.json'],check=True,stdout=subprocess.DEVNULL)
subprocess.run(['objcopy','--strip-debug',o/'compiler',o/'stripped'],check=True)
resources=re.findall(r'__RESOURCE__ (.*)',log)[-1].split()
result={'status':'PASS','wall_seconds':elapsed,'user_seconds':float(resources[0]),'system_seconds':float(resources[1]),'peak_child_rss_kib':int(resources[2]),'jobs':a.jobs,'profile':a.profile,'input_compiler_sha256':sha(a.compiler),'source_sha256':hashlib.sha256(json.dumps(frozen,sort_keys=True).encode()).hexdigest(),'stripped_sha256':sha(o/'stripped'),'llvm_directory':str(d),'unit_ir_hashes':{f.name:sha(f) for f in sorted(d.glob('*.ll')) if not f.name.endswith('.native.ll')},'footprint':json.loads((o/'footprint.json').read_text())['summary']}
(o/'result.json').write_text(json.dumps(result,indent=2));print(json.dumps({k:v for k,v in result.items() if k!='unit_ir_hashes'},indent=2))
