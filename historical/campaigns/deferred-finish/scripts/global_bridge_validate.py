#!/usr/bin/env python3
import argparse, os, subprocess, json, re
from pathlib import Path
p=argparse.ArgumentParser();p.add_argument('--compiler',type=Path,required=True);p.add_argument('--zig',type=Path,required=True);p.add_argument('--work',type=Path,required=True);a=p.parse_args()
root=Path(__file__).resolve().parents[2];work=a.work.resolve();work.mkdir(parents=True,exist_ok=True)
base=dict(os.environ,CLYTH_HOME=str(root),CLYTH_DISTRIBUTION_ROOT=str(root),CLYTH_ZIG=str(a.zig.resolve()),CLYTH_CORE_IR='1',CLYTH_PRODUCTION_LTO='off',CLYTH_CORE_DEFERRED_ELISION='1',CLYTH_CORE_DEFERRED_STATS='1',CLYTH_CORE_IR_STATS='1',CLYTH_KEEP_TEMP='1')
for k,n in [('CLYTH_ZIG_CC','zig-c.sh'),('CLYTH_ZIG_CXX','zig-c++.sh'),('CLYTH_ZIG_AR','zig-ar.sh')]:base[k]=str(root/'scripts'/n)

def build(source,out,slot,lineage='',timeout=900):
 env=dict(base,CLYTH_CORE_DEFERRED_SLOT=slot)
 if lineage: env['CLYTH_CORE_DEFERRED_LINEAGE']=lineage
 q=subprocess.run([str(a.compiler.resolve()),'build',str(source),'--mecc=true','-j1','-o',str(out)],cwd=root,env=env,capture_output=True,text=True,timeout=timeout)
 log=q.stdout+q.stderr;out.with_suffix('.log').write_text(log)
 return q.returncode,log

rows={}
case=root/'deferred-finish/tests/generation_static_transport_matched.clyth';exe=work/'generation_static_transport'
rc,log=build(case,exe,'Socket.pending')
assert rc==0,log[-6000:]
r=subprocess.run([str(exe)],capture_output=True,text=True,timeout=60);assert r.returncode==0,(r.stdout,r.stderr)
assert re.search(r'CLYTH_CORE_DEFERRED_GLOBAL Socket.pending valid=1\b',log),log[-6000:]
assert re.search(r'CLYTH_CORE_DEFERRED_FUNCTION_PLAN install .*static-allocations=1\b',log),log[-6000:]
rows['fixture']={'run':'PASS','global':re.findall(r'CLYTH_CORE_DEFERRED_GLOBAL[^\n]*',log),'plans':re.findall(r'CLYTH_CORE_DEFERRED_FUNCTION_PLAN[^\n]*',log)}
# Force H2 module analysis without starting a server.
diag=work/'h2diag.clyth';diag.write_text('import h2o_clyth\nint32 main(){return 0}\n');h2exe=work/'h2diag'
rc,log=build(diag,h2exe,'H2Socket.writeBatch','h2LoopRunPending',1200)
assert rc==0,log[-6000:]
assert 'CLYTH_DEFERRED_CERTIFICATE H2Socket.writeBatch ' in log,log[-6000:]
rows['h2']={'returncode':rc,'certificate':re.findall(r'CLYTH_DEFERRED_CERTIFICATE[^\n]*',log),'global':re.findall(r'CLYTH_CORE_DEFERRED_GLOBAL[^\n]*',log),'plans':re.findall(r'CLYTH_CORE_DEFERRED_FUNCTION_PLAN[^\n]*',log)}
(work/'global-bridge.json').write_text(json.dumps(rows,indent=2))
print(json.dumps(rows,indent=2))
