#!/usr/bin/env python3
"""Test-only allocation interception for the complete positive/negative corpus."""
import argparse,hashlib,json,os,subprocess
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/'runtime-final/scripts'))
from heap_baseline import json_global_heap_only
p=argparse.ArgumentParser();p.add_argument('--compiler',type=Path,required=True);p.add_argument('--zig',type=Path,required=True);p.add_argument('--out',type=Path,required=True);a=p.parse_args();r=Path(__file__).resolve().parents[2];b=a.out.resolve();b.mkdir(parents=True,exist_ok=True)
e=dict(os.environ,CLYTH_HOME=str(r),CLYTH_DISTRIBUTION_ROOT=str(r),CLYTH_ZIG=str(a.zig.resolve()),CLYTH_CORE_IR='1',CLYTH_PRODUCTION_LTO='off',CLYTH_CORE_NATIVE_OBSERVERS='0')
cc=r/'scripts/zig-c.sh';obj=b/'heap.o';subprocess.run([cc,'-c',r/'ecosystem/tests/heap_counters.c','-o',obj],env=e,check=True)
wrapper=b/'heap-cc.py';wrapper.write_text(r'''#!/usr/bin/env python3
import os,sys,re
from pathlib import Path
a=sys.argv[1:]
for v in a:
 if v.endswith('.ll') and Path(v).is_file():
  p=Path(v);s=p.read_text()
  for n in ['malloc','calloc','realloc','free']:s=re.sub('@'+n+r'\b', '@clyth_test_'+n,s)
  p.write_text(s)
if any(v.endswith('.c') for v in a):a += ['-D'+n+'=clyth_test_'+n for n in ['malloc','calloc','realloc','free']]
if not any(v in a for v in ['-c','-S','-E']):a += [HEAP_OBJECT]
os.execv(CC,[CC]+a)
'''.replace('HEAP_OBJECT',repr(str(obj))).replace('CC',repr(str(cc))));wrapper.chmod(0o755);e['CLYTH_ZIG_CC']=str(wrapper);rows=[]
for disabled in [True,False]:
 for name in ['observation_windows','character_core','web_token_correctness']:
  label=name+('-disabled' if disabled else '-enabled');exe=b/label;env=e|{'CLYTH_CORE_IR_DISABLE':'observation-window' if disabled else '', 'CLYTH_CORE_CHARACTER_LITERALS':'0' if disabled else '1'}
  with (b/(label+'.log')).open('w') as f:subprocess.run([a.compiler.resolve(),'build',r/'optimizer/tests'/(name+'.clyth'),'--mecc=true','-j4','-o',exe],env=env,stdout=f,stderr=subprocess.STDOUT,check=True)
  x=subprocess.run([exe],capture_output=True,timeout=60);row={'name':label,'exit_code':x.returncode,'stderr':x.stderr.decode(),'binary_sha256':hashlib.sha256(exe.read_bytes()).hexdigest()};rows.append(row);assert x.returncode==0 and (json_global_heap_only(row['stderr']) if name=='web_token_correctness' else 'HEAP_FINAL 0 0' in row['stderr']),row;print(label,'PASS',flush=True)
(b/'results.json').write_text(json.dumps({'status':'PASS','scope':'Generated/native allocations intercepted; no dynamic outstanding allocations; JSON-importing cases retain exactly eight verified numeric table allocations (11608 bytes) at process teardown; enabled/disabled; not ASan/TSan.','rows':rows},indent=2))
