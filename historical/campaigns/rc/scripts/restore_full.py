#!/usr/bin/env python3
"""Validate the exact delivered archive, using an existing verified recovery compiler.

All generated binaries and receipts stay outside the source archive. Performance
controls are frozen binaries prepared from the same test sources before packaging.
"""
import argparse,hashlib,json,os,subprocess,time
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/'runtime-final/scripts'))
from heap_baseline import json_global_heap_only
p=argparse.ArgumentParser()
for name in ['archive','compiler','zig','out','controls']:p.add_argument('--'+name,type=Path,required=True)
a=p.parse_args();o=a.out.resolve();o.mkdir(parents=True,exist_ok=False);origin=Path(__file__).resolve().parents[2];rows=[]
def run(name,cmd,root=origin,timeout=2400):
 start=time.monotonic()
 with (o/(name+'.log')).open('w') as log:q=subprocess.run([str(x) for x in cmd],cwd=root,env=os.environ,stdout=log,stderr=subprocess.STDOUT,timeout=timeout)
 rows.append(dict(gate=name,status='PASS' if q.returncode==0 else 'FAIL',seconds=time.monotonic()-start));(o/'results.json').write_text(json.dumps(dict(status='RUNNING' if q.returncode==0 else 'FAIL',rows=rows),indent=2));print(name,rows[-1]['status'],flush=True)
 if q.returncode:raise SystemExit(q.returncode)
run('archive-rebuild',['python3',origin/'exceptions/scripts/restore.py','--archive',a.archive.resolve(),'--compiler',a.compiler.resolve(),'--zig',a.zig.resolve(),'--out',o/'checkpoint'])
r=o/'checkpoint/source';compiler=o/'checkpoint/compiler';expected=json.loads((r/'exceptions/results/convergence-final.json').read_text())['samples'][0]
for name,jobs in [('self-host',4),('serial',1)]:
 run(name,['python3',r/'throughput/scripts/build_sample.py','--compiler',compiler,'--zig',a.zig.resolve(),'--out',o/name,'--jobs',jobs],r)
 result=json.loads((o/name/'result.json').read_text());assert result['unit_ir_hashes']==expected['unit_ir_hashes'];assert result['stripped_sha256']==expected['stripped_sha256']
run('full-gates',['python3',r/'rc/scripts/validate_batch.py','--compiler',compiler,'--zig',a.zig.resolve(),'--out',o/'validation'],r)
run('lifetime-build',['python3',r/'ecosystem/tests/build_web_lifetime.py','--compiler',compiler,'--zig',a.zig.resolve(),'--out',o/'lifetime','--heap-stats'],r)
run('lifetime',['python3',r/'ecosystem/tests/web_lifetime.py',o/'lifetime/server','--requests','12000','--expect-bounded','--out',o/'lifetime/results.json'],r)
assert json_global_heap_only(json.loads((o/'lifetime/results.json').read_text())['stderr'])
run('primitive-build',['python3',r/'benchmarks/codegen_oracle/primitive_equivalence.py','--compiler',compiler,'--zig',a.zig.resolve(),'--out',o/'primitives','--samples','1'],r)
run('json-build',['python3',r/'ecosystem/tests/build_json_controls.py','--compiler',compiler,'--zig',a.zig.resolve(),'--out',o/'json'],r)
env=dict(os.environ,CLYTH_HOME=str(r),CLYTH_DISTRIBUTION_ROOT=str(r),CLYTH_ZIG=str(a.zig.resolve()),CLYTH_CORE_IR='1',CLYTH_PRODUCTION_LTO='off')
with (o/'runtime-build.log').open('w') as log:subprocess.run([compiler,'build',r/'rc/tests/runtime_perf.clyth','--mecc=true','-j4','-o',o/'runtime'],env=env,cwd=r,stdout=log,stderr=subprocess.STDOUT,check=True)
# No compilation overlaps these pinned performance checks.
run('copy-runtime',['python3',r/'rc/scripts/measure_copy.py','--baseline',a.controls/'copy-kernel/baseline','--candidate',o/'validation/scalar_copy_bench','--out',o/'copy-runtime.json'],r)
run('primitive-runtime',['python3',r/'throughput/scripts/measure_primitives.py','--baseline',a.controls/'primitives-baseline','--candidate',o/'primitives','--out',o/'primitive-runtime','--reps','15'],r)
run('runtime',['python3',r/'rc/scripts/measure_runtime.py','--baseline',a.controls/'perf-assets/runtime-baseline','--candidate',o/'runtime','--out',o/'runtime-performance.json','--reps','5'],r)
run('json-runtime',['python3',r/'rc/scripts/measure_json.py','--baseline',a.controls/'json-baseline','--candidate',o/'json','--out',o/'json-performance','--reps','3'],r)
run('web-runtime',['python3',r/'rc/scripts/measure_web.py','--server',a.controls/'validation/web_ladder','--candidate',o/'validation/web_ladder','--client',a.controls/'http-load','--out',o/'web-performance','--requests','30000','--reps','3','--cases','plaintext','json'],r)
manifest=json.loads((r/'RELEASE_CHECKPOINT.json').read_text())
for name,digest in manifest['files'].items():assert hashlib.sha256((r/name).read_bytes()).hexdigest()==digest,'restored source changed: '+name
(o/'results.json').write_text(json.dumps(dict(status='PASS',archive_sha256=hashlib.sha256(a.archive.read_bytes()).hexdigest(),restored_source_files=len(manifest['files']),exact_llvm_units=len(expected['unit_ir_hashes']),stripped_sha256=expected['stripped_sha256'],rows=rows,scope='Exact archive extraction; recovery rebuild; self-host and j1/j4; full release/runtime/exception/web/LSP gates; lifetime stress; representative pinned performance controls. No source-file edits during restore.'),indent=2))
