#!/usr/bin/env python3
"""Rebuild all runtime-final controls and execute pinned deterministic oracles."""
import argparse,json,os,subprocess,time
from pathlib import Path
p=argparse.ArgumentParser();p.add_argument('--compiler',type=Path,required=True);p.add_argument('--zig',type=Path,required=True);p.add_argument('--out',type=Path,required=True);a=p.parse_args();r=Path(__file__).resolve().parents[2];o=a.out.resolve();o.mkdir(parents=True,exist_ok=True);rows=[]
e=dict(os.environ,CLYTH_HOME=str(r),CLYTH_DISTRIBUTION_ROOT=str(r),CLYTH_ZIG=str(a.zig.resolve()),CLYTH_CORE_IR='1',CLYTH_PRODUCTION_LTO='off',CLYTH_KEEP_TEMP='1')
def run(name,cmd,env=None):
 t=time.monotonic()
 with (o/(name+'.log')).open('w') as log:q=subprocess.run([str(v) for v in cmd],cwd=r,env=e|dict(env or {}),stdout=log,stderr=subprocess.STDOUT,timeout=900)
 rows.append(dict(gate=name,status='PASS' if q.returncode==0 else 'FAIL',seconds=time.monotonic()-t));(o/'results.json').write_text(json.dumps(dict(status='RUNNING' if q.returncode==0 else 'FAIL',rows=rows),indent=2));print(name,rows[-1]['status'],flush=True)
 if q.returncode:raise SystemExit(q.returncode)
cc=r/'scripts/zig-c.sh';up=r/'ecosystem/upstream/yyjson/src';tests=r/'runtime-final/tests';scripts=r/'runtime-final/scripts'
run('upstream-object',[cc,'-c',up/'yyjson.c','-o',o/'yyjson.o'])
for name,source in [('numeric','numeric'),('parse-numeric','parse_numeric'),('options','options'),('mutation','mutation'),('utilities','utilities'),('incremental','incremental')]:
 run('build-'+name+'-oracle',[cc,'-I',up,tests/(source+'_oracle.c'),o/'yyjson.o','-o',o/(name+'-oracle')])
 run('build-'+name,[a.compiler.resolve(),'build',tests/(source+'_cli.clyth'),'--mecc=true','-j4','-o',o/name])
for name in ['stream','stream_state','nested_owner_repro','direct_owner_repro','index_receiver_cleanup']:
 source='stream_cli' if name=='stream' else name
 run('build-'+name,[a.compiler.resolve(),'build',tests/(source+'.clyth'),'--mecc=true','-j4','-o',o/name])
 if name!='stream':run(name,[o/name])
for name in ['numeric','options','mutation','utilities','stream','incremental']:
 run(name+'-differential',['python3',scripts/(name+'_differential.py'),'--bin',o,'--out',o/(name+'-differential')])
run('format-flags',['python3',scripts/'format_flags.py','--bin',o,'--input',o/'numeric-differential/bits.bin','--out',o/'format-flags.json'])
run('heap-object',[cc,'-c',r/'ecosystem/tests/heap_counters.c','-o',o/'heap.o'])
w=o/'heap-cc.py';w.write_text('''#!/usr/bin/env python3
import os,sys,re
from pathlib import Path
a=sys.argv[1:]
for v in a:
 if v.endswith('.ll') and Path(v).is_file():
  p=Path(v);s=p.read_text()
  for n in ['malloc','calloc','realloc','free']:s=re.sub('@'+n+r'\\b','@clyth_test_'+n,s)
  p.write_text(s)
if any(v.endswith('.c') for v in a):a += ['-D'+n+'=clyth_test_'+n for n in ['malloc','calloc','realloc','free']]
if not any(v in a for v in ['-c','-S','-E']):a += [HEAP]
os.execv(CC,[CC]+a)
'''.replace('HEAP',repr(str(o/'heap.o'))).replace('CC',repr(str(cc))));w.chmod(0o755)
for name in ['allocator','allocator_thread','json_pool']:
 run('build-'+name,[a.compiler.resolve(),'build',tests/(name+'.clyth'),'--mecc=true','-j4','-o',o/name],{'CLYTH_ZIG_CC':str(w),'CLYTH_CORE_NATIVE_OBSERVERS':'0'})
 run(name,[o/name]);assert 'HEAP_FINAL 8 11608' in (o/(name+'.log')).read_text(),name
# Fixed lazy __clyth_init_globals numeric tables: four primitive payloads plus headers.
# Dynamic custom allocations are separately asserted exactly balanced after every round.
(o/'results.json').write_text(json.dumps(dict(status='PASS',rows=rows,numeric_global_storage=dict(allocations=8,bytes=11608,payload_bytes=[10688,512,160,184],headers=4*16,scope='process-lifetime cached-power tables; dynamic allocator tests balance each round')),indent=2))
