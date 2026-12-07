#!/usr/bin/env python3
"""Rebuild allocator-policy, Unicode-position and owned-file-input regressions."""
import argparse,json,os,subprocess,time
from pathlib import Path
p=argparse.ArgumentParser();p.add_argument('--compiler',type=Path,required=True);p.add_argument('--zig',type=Path,required=True);p.add_argument('--out',type=Path,required=True);a=p.parse_args();r=Path(__file__).resolve().parents[2];o=a.out.resolve();o.mkdir(parents=True,exist_ok=True);tests=r/'runtime-final/tests';scripts=r/'runtime-final/scripts';cc=r/'scripts/zig-c.sh';rows=[]
e=dict(os.environ,CLYTH_HOME=str(r),CLYTH_DISTRIBUTION_ROOT=str(r),CLYTH_ZIG=str(a.zig.resolve()),CLYTH_CORE_IR='1',CLYTH_PRODUCTION_LTO='off')
def run(name,cmd,extra=None):
 start=time.monotonic()
 with (o/(name+'.log')).open('w') as log:subprocess.run([str(x) for x in cmd],env=e|dict(extra or {}),cwd=r,stdout=log,stderr=subprocess.STDOUT,check=True,timeout=600)
 rows.append(dict(gate=name,status='PASS',seconds=time.monotonic()-start));print(name,'PASS',flush=True)
run('upstream',[cc,'-O2','-c',r/'ecosystem/upstream/yyjson/src/yyjson.c','-o',o/'yyjson.o'])
run('heap',[cc,'-O2','-c',r/'ecosystem/tests/heap_counters.c','-o',o/'heap.o'])
w=o/'heap-cc.py';w.write_text('''#!/usr/bin/env python3
import os,re,sys
from pathlib import Path
a=sys.argv[1:]
for v in a:
 if v.endswith('.ll') and Path(v).is_file():
  p=Path(v);s=p.read_text()
  for n in ['malloc','calloc','realloc','free']:s=re.sub('@'+n+r'\\b','@clyth_test_'+n,s)
  p.write_text(s)
if any(v.endswith('.c') for v in a):a+=['-D'+n+'=clyth_test_'+n for n in ['malloc','calloc','realloc','free']]
if not any(v in a for v in ['-c','-S','-E']):a += [HEAP]
os.execv(CC,[CC]+a)
'''.replace('HEAP',repr(str(o/'heap.o'))).replace('CC',repr(str(cc))));w.chmod(0o755)
for name in ['policy','location']:
 run('build-'+name+'-oracle',[cc,'-O2','-I',r/'ecosystem/upstream/yyjson/src',tests/(name+'_oracle.c'),o/'yyjson.o','-o',o/(name+'-oracle')])
 run('build-'+name,[a.compiler.resolve(),'build',tests/(name+'_cli.clyth'),'--mecc=true','-j4','-o',o/name],{'CLYTH_ZIG_CC':str(w)} if name=='policy' else {})
 run(name,['python3',scripts/(name+'_differential.py'),'--bin',o,'--out',o/(name+'-results')])
run('build-file-text',[a.compiler.resolve(),'build',tests/'file_text_owner.clyth','--mecc=true','-j4','-o',o/'file-text'],{'CLYTH_ZIG_CC':str(w)})
(o/'input.bin').write_bytes(b'a\0b\nz');run('file-text',[o/'file-text',o/'input.bin']);assert 'HEAP_FINAL 0 0' in (o/'file-text.log').read_text()
(o/'results.json').write_text(json.dumps(dict(status='PASS',rows=rows),indent=2))
