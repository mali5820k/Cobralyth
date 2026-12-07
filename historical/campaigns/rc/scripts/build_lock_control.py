#!/usr/bin/env python3
"""Test-only generated-runtime lock controls. No production source is edited."""
import argparse,os,subprocess
from pathlib import Path
p=argparse.ArgumentParser();p.add_argument('--compiler',type=Path,required=True);p.add_argument('--zig',type=Path,required=True);p.add_argument('--out',type=Path,required=True);p.add_argument('--mode',choices=['count','mutex','spin64'],required=True);a=p.parse_args();r=Path(__file__).resolve().parents[2];a.out.mkdir(parents=True,exist_ok=True)
wrapper=a.out/'cc.py';wrapper.write_text('''#!/usr/bin/env python3
import os,sys
from pathlib import Path
args=sys.argv[1:]
for arg in args:
 if arg.endswith('/clyth_mecc_runtime.c'):
  p=Path(arg);s=p.read_text()
  if MODE=='count':
   s=s.replace('static atomic_bool estate_runtime_locked;', '#include <stdio.h>\\nstatic atomic_ullong rc_lock_yields;\\n__attribute__((destructor)) static void rc_lock_report(void){fprintf(stderr,"RC_LOCK_YIELDS %llu\\\\n",(unsigned long long)rc_lock_yields); }\\nstatic atomic_bool estate_runtime_locked;')
   s=s.replace('if(++spins==1024){sched_yield();spins=0;}', 'if(++spins==1024){atomic_fetch_add(&rc_lock_yields,1);sched_yield();spins=0;}')
  elif MODE=='spin64':s=s.replace('if(++spins==1024)', 'if(++spins==64)')
  else:
   start=s.index('static atomic_bool estate_runtime_locked;');end=s.index('static void estate_runtime_enter',start)
   s=s[:start]+"static pthread_mutex_t estate_runtime_mutex=PTHREAD_MUTEX_INITIALIZER;\\nstatic _Thread_local unsigned estate_runtime_depth;\\nstatic void estate_runtime_lock(void){if(pthread_mutex_lock(&estate_runtime_mutex)!=0)abort();}\\nstatic void estate_runtime_unlock(void){if(pthread_mutex_unlock(&estate_runtime_mutex)!=0)abort();}\\n"+s[end:]
  p.write_text(s)
os.execv(CC,[CC]+args)
'''.replace('MODE',repr(a.mode)).replace('CC',repr(str(r/'scripts/zig-c.sh'))));wrapper.chmod(0o755)
env=dict(os.environ,CLYTH_HOME=str(r),CLYTH_DISTRIBUTION_ROOT=str(r),CLYTH_ZIG=str(a.zig.resolve()),CLYTH_ZIG_CC=str(wrapper.resolve()),CLYTH_CORE_IR='1',CLYTH_PRODUCTION_LTO='off',CLYTH_KEEP_TEMP='1')
with (a.out/'build.log').open('w') as log:subprocess.run([a.compiler.resolve(),'build',r/'rc/tests/web_ladder.clyth','--mecc=true','-j4','-o',a.out.resolve()/'server'],env=env,stdout=log,stderr=subprocess.STDOUT,check=True)
