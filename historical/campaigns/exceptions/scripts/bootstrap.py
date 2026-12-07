#!/usr/bin/env python3
"""Stage from the verified pre-exception recovery compiler, then canonical source.

The old compiler cannot parse the new concurrency try/catch bodies. Only stage1
uses the unmodified historical concurrency source; stage2 uses canonical source.
This is a recovery self-host bootstrap, not a Go-seed compiler backport.
"""
import argparse,hashlib,json,os,re,shutil,subprocess,time
from pathlib import Path
p=argparse.ArgumentParser();p.add_argument('--seed',type=Path,required=True);p.add_argument('--zig',type=Path,required=True);p.add_argument('--out',type=Path,required=True);a=p.parse_args();r=Path(__file__).resolve().parents[2];out=a.out.resolve();out.mkdir(parents=True,exist_ok=False)
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
compat=r/'exceptions/bootstrap/concurrency-20261022.clyth';assert sha(compat)=='f2bba4a7cde069640b243e146b3046410fb9a2bbad77aea772c5fa22b7321ab6'
stage=out/'compat-source';shutil.copytree(r,stage,symlinks=True,ignore=shutil.ignore_patterns('.git','__pycache__','.build','build','dist','results'))
shutil.copy2(compat,stage/'module-src/runtime/concurrency/src/concurrency.clyth')
rows=[];compiler=a.seed.resolve()
for name,root in [('stage1',stage),('canonical',r)]:
 env=dict(os.environ,CLYTH_HOME=str(root),CLYTH_DISTRIBUTION_ROOT=str(root),CLYTH_ZIG=str(a.zig.resolve()),CLYTH_CORE_IR='1',CLYTH_PRODUCTION_LTO='off',CLYTH_KEEP_TEMP='1');exe=out/name;start=time.monotonic()
 with (out/(name+'.log')).open('w') as log:q=subprocess.run([compiler,'build',root/'compiler/clyth/bootstrap-v1/cmd/clyth/main.clyth','--mecc=true','-j4','-o',exe],cwd=root,env=env,stdout=log,stderr=subprocess.STDOUT,timeout=900)
 row={'stage':name,'exit':q.returncode,'seconds':time.monotonic()-start};rows.append(row);assert q.returncode==0,row
 q=subprocess.run([exe,'--core-ir-self-test'],capture_output=True,text=True,timeout=60);assert q.returncode==0,(name,q.stdout,q.stderr)
 temp=Path(re.findall(r'temporary build directory: (.+)',(out/(name+'.log')).read_text())[-1]);row.update(binary_sha256=sha(exe),unit_ir_hashes={f.name:sha(f) for f in sorted(temp.glob('*.ll')) if not f.name.endswith('.native.ll')},status='PASS');compiler=exe;print(json.dumps({k:v for k,v in row.items() if k!='unit_ir_hashes'}),flush=True)
 (out/'results.json').write_text(json.dumps({'seed_sha256':sha(a.seed),'compatibility_source_sha256':sha(compat),'rows':rows},indent=2))
