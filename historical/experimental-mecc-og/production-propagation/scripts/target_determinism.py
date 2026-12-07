#!/usr/bin/env python3
"""Fixed-generator OG j1/j4 comparison. NOT OG self-host convergence/zero-live."""
import argparse,hashlib,json,os,re,subprocess,time
from pathlib import Path
ROOT=Path(__file__).resolve().parents[3]
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def units(log):
 matches=re.findall(r'temporary build directory:\s*(.+)',log.read_text())
 directory=Path(matches[-1].strip())
 return {p.name:sha(p) for p in sorted(directory.glob('unit-*.ll')) if re.fullmatch(r'unit-\d+\.ll',p.name)}
p=argparse.ArgumentParser();p.add_argument('--compiler',type=Path,required=True);p.add_argument('--zig',type=Path,required=True);p.add_argument('--j4-log',type=Path,required=True);p.add_argument('--j4-executable',type=Path,required=True);p.add_argument('--work',type=Path,required=True);a=p.parse_args();w=a.work.resolve();w.mkdir(parents=True,exist_ok=True)
env=dict(os.environ,CLYTH_HOME=str(ROOT),CLYTH_DISTRIBUTION_ROOT=str(ROOT),CLYTH_ZIG=str(a.zig.resolve()),CLYTH_CORE_IR='1',CLYTH_PRODUCTION_LTO='off',CLYTH_KEEP_TEMP='1',CLYTH_OWNERSHIP_MODE='og',CLYTH_OG_AGGREGATE_ENTRY='0',CLYTH_OG_ACCOUNTING='0')
for key,name in [('CLYTH_ZIG_CC','zig-c.sh'),('CLYTH_ZIG_CXX','zig-c++.sh'),('CLYTH_ZIG_AR','zig-ar.sh')]:env[key]=str(ROOT/'scripts'/name)
compiler_sources={str(f.relative_to(ROOT)):sha(f) for f in sorted((ROOT/'compiler/clyth/bootstrap-v1').rglob('*.clyth'))}
started=time.monotonic();out=w/'target-j1';log=w/'build.log'
with log.open('w') as f:q=subprocess.run([str(a.compiler.resolve()),'build',str(ROOT/'compiler/clyth/bootstrap-v1/cmd/clyth/main.clyth'),'--mecc=true','-j1','-o',str(out)],cwd=ROOT,env=env,stdout=f,stderr=subprocess.STDOUT,timeout=1800)
r=dict(scope='Fixed production-hosted generator -> OG targets. NOT OG self-host convergence or compiler zero-live.',buildCode=q.returncode,seconds=time.monotonic()-started,generatorSha256=sha(a.compiler),status='FAIL')
if q.returncode==0:
 r['j1Units']=units(log);r['j4Units']=units(a.j4_log);r['exactLLVM']=r['j1Units']==r['j4Units'];r['unitCount']=len(r['j1Units'])
 for name,exe in [('j1',out),('j4',a.j4_executable.resolve())]:
  stripped=w/(name+'-stripped');subprocess.run(['objcopy','--strip-debug',str(exe),str(stripped)],check=True);r[name+'StrippedSha256']=sha(stripped)
 r['exactStripped']=r['j1StrippedSha256']==r['j4StrippedSha256'];r['sameCompilerSources']=all(sha(ROOT/name)==digest for name,digest in compiler_sources.items());r['status']='PASS' if r['exactLLVM'] and r['exactStripped'] and r['sameCompilerSources'] else 'FAIL'
(w/'result.json').write_text(json.dumps(r,indent=2)+'\n');print(json.dumps({k:v for k,v in r.items() if k not in ['j1Units','j4Units']}));raise SystemExit(r['status']!='PASS')
