#!/usr/bin/env python3
"""Build current source through independent Stage 1 and verify fixed output."""
import argparse, hashlib, json, os, re, subprocess, time
from pathlib import Path
p=argparse.ArgumentParser()
p.add_argument('--compiler',type=Path,required=True)
p.add_argument('--zig',type=Path,required=True)
p.add_argument('--work',type=Path,required=True)
a=p.parse_args();root=Path(__file__).resolve().parents[2];work=a.work.resolve();work.mkdir(parents=True,exist_ok=False)
env=dict(os.environ,CLYTH_HOME=str(root),CLYTH_DISTRIBUTION_ROOT=str(root),CLYTH_ZIG=str(a.zig.resolve()),CLYTH_CORE_IR='1',CLYTH_PRODUCTION_LTO='off',CLYTH_KEEP_TEMP='1')
for k,n in [('CLYTH_ZIG_CC','zig-c.sh'),('CLYTH_ZIG_CXX','zig-c++.sh'),('CLYTH_ZIG_AR','zig-ar.sh')]:env[k]=str(root/'scripts'/n)
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
source={str(p.relative_to(root)):sha(p) for p in (root/'compiler/clyth').rglob('*.clyth')}
rows=[];compiler=a.compiler.resolve()
for name,jobs in [('stage2',4),('fixed-j1',1),('fixed-j4',4)]:
 out=work/name;out.mkdir();start=time.monotonic()
 with (out/'build.log').open('w') as f:
  q=subprocess.run([str(compiler),'build',str(root/'compiler/clyth/bootstrap-v1/cmd/clyth/main.clyth'),'--mecc=true','-j'+str(jobs),'-o',str(out/'clyth')],cwd=root,env=env,stdout=f,stderr=subprocess.STDOUT,timeout=1800)
 assert q.returncode==0,(name,(out/'build.log').read_text()[-5000:])
 q=subprocess.run([str(out/'clyth'),'--core-ir-self-test'],env=env,capture_output=True,text=True,timeout=120)
 assert q.returncode==0,(name,q.stdout,q.stderr)
 temp=Path(re.findall(r'temporary build directory: (.+)',(out/'build.log').read_text())[-1])
 units={p.name:sha(p) for p in sorted(temp.glob('*.ll')) if not p.name.endswith('.native.ll')};assert units
 stripped=out/'stripped';subprocess.run(['objcopy','--strip-debug',str(out/'clyth'),str(stripped)],check=True)
 rows.append({'name':name,'jobs':jobs,'seconds':time.monotonic()-start,'binarySha256':sha(out/'clyth'),'strippedSha256':sha(stripped),'units':units,'coreSelfTest':'PASS'})
 (work/'progress.json').write_text(json.dumps(rows,indent=2));print(name,'PASS',len(units),flush=True)
 if name=='stage2':compiler=out/'clyth'
assert all(r['units']==rows[0]['units'] for r in rows),'LLVM convergence mismatch'
assert len({r['strippedSha256'] for r in rows})==1,'stripped executable convergence mismatch'
assert all(sha(root/p)==h for p,h in source.items()),'source changed'
result={'status':'PASS','sameSource':True,'exactUnits':len(rows[0]['units']),'j1j4':'PASS','strippedExecutable':'PASS','builds':rows}
(root/'deferred-finish/results/convergence.json').write_text(json.dumps(result,indent=2));print('CONVERGENCE PASS',flush=True)
