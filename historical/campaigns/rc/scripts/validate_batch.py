#!/usr/bin/env python3
"""Run the existing full gates plus RC-specific checks; keep concise receipts."""
import argparse,json,os,subprocess,time
from pathlib import Path
p=argparse.ArgumentParser();p.add_argument('--compiler',type=Path,required=True);p.add_argument('--baseline',type=Path);p.add_argument('--zig',type=Path,required=True);p.add_argument('--out',type=Path,required=True);a=p.parse_args()
r=Path(__file__).resolve().parents[2];o=a.out.resolve();o.mkdir(parents=True,exist_ok=True)
env=dict(os.environ,CLYTH_HOME=str(r),CLYTH_DISTRIBUTION_ROOT=str(r),CLYTH_ZIG=str(a.zig.resolve()),CLYTH_CORE_IR='1',CLYTH_PRODUCTION_LTO='off',CLYTH_KEEP_TEMP='1')
for n in ['optimizer/results','release/results','rvo/results','ecosystem/results']:(r/n).mkdir(parents=True,exist_ok=True)
rows=[]
def run(name,cmd,cwd=r,timeout=1800,extra_env=None):
 start=time.monotonic()
 with (o/(name+'.log')).open('w') as log:q=subprocess.run([str(x) for x in cmd],cwd=cwd,env=env|dict(extra_env or {}),stdout=log,stderr=subprocess.STDOUT,timeout=timeout)
 rows.append(dict(gate=name,status='PASS' if q.returncode==0 else 'FAIL',seconds=time.monotonic()-start))
 (o/'results.json').write_text(json.dumps(dict(status='RUNNING' if q.returncode==0 else 'FAIL',rows=rows),indent=2));print(name,rows[-1]['status'],flush=True)
 if q.returncode:raise SystemExit(q.returncode)
def gate(name,script,extra=()):
 run(name,['python3',r/script,'--compiler',a.compiler.resolve(),'--zig',a.zig.resolve(),'--out',o/name,*extra])
gate('coherent-release','optimizer/scripts/validate.py')
gate('exception-focused','exceptions/scripts/focused.py')
gate('exception-heap','exceptions/scripts/heap.py')
run('scalar-heap-build',[a.compiler.resolve(),'build',r/'rc/tests/scalar_observation.clyth','--mecc=true','-j4','-o',o/'scalar-heap'],extra_env={'CLYTH_CORE_NATIVE_OBSERVERS':'0','CLYTH_ZIG_CC':str(o/'exception-heap/heap-cc.py')})
run('scalar-heap',[o/'scalar-heap'])
assert 'HEAP_FINAL 0 0' in (o/'scalar-heap.log').read_text()
gate('exception-guards','exceptions/scripts/guards.py')
gate('throughput-focused','throughput/scripts/focused.py')
gate('scalar-observation','rc/scripts/scalar_observation.py',['--baseline',a.baseline.resolve()] if a.baseline else [])
run('exception-stress',['python3',r/'exceptions/scripts/stress.py','--binaries',o/'exception-heap','--out',o/'exception-stress'])
run('packet-sanitizers',['python3',r/'exceptions/scripts/sanitizers.py','--out',o/'packet-sanitizers'])
run('publication',['python3',r/'rc/tests/bench_deploy_test.py'])
for name in ['routes','web_ladder','web_validation','scalar_copy_bench']:
 run('build-'+name,[a.compiler.resolve(),'build',r/'rc/tests'/(name+'.clyth'),'--mecc=true','-j4','-o',o/name])
run('routes',[o/'routes'])
run('web-protocol',['python3',r/'rc/tests/web_protocol.py',o/'web_ladder','--out',o/'web-protocol.json'])
run('web-state',['python3',r/'rc/tests/web_state.py',o/'web_validation','--out',o/'web-state.json'])
run('socket-parts-build',[r/'scripts/zig-c.sh',r/'rc/tests/socket_parts.c',r/'module-src/runtime/web/c-binding/src/socket_binding.c','-pthread','-o',o/'socket-parts'])
run('socket-parts',[o/'socket-parts'])
go=os.environ.get('CLYTH_GO','go');run('lsp-build',[go,'build','-buildvcs=false','./...'],r/'lsp/server',extra_env={'CGO_ENABLED':'0'})
run('extension-syntax',['node','--check',r/'lsp/editors/vscode/extension.js'])
(o/'results.json').write_text(json.dumps(dict(status='PASS',compiler=str(a.compiler.resolve()),rows=rows),indent=2))
