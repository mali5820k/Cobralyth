# SPDX-FileCopyrightText: 2022 Muhammad H. Ali (mali5820k)
# SPDX-License-Identifier: MIT
"""Build the single-thread allocation diagnostic against public server objects."""
from pathlib import Path
import sys,os,subprocess
root=Path(__file__).resolve().parents[3]
prefix=Path(sys.argv[1]).resolve().parents[1]
inputs=Path(sys.argv[2]).resolve()
out=Path(sys.argv[3]).resolve();out.mkdir(parents=True,exist_ok=True)
cache=Path(sys.argv[4]).resolve()
zig=next((prefix/'zig').glob('*/*/zig'))
env=dict(os.environ,TMPDIR=str(out),ZIG_GLOBAL_CACHE_DIR=str(cache/'zig-global'),
    ZIG_LOCAL_CACHE_DIR=str(cache/'zig-local'),CLYTH_ZIG=str(zig),CLYTH_ZIG_TARGET='x86_64-linux-musl',CLYTH_ZIG_STATIC='1',CLYTH_PRODUCTION_LTO='off')
def run(*args,**kw):return subprocess.run(args,cwd=out,env=env,check=True,**kw)
cc=prefix/'libexec/zig-c.sh'
run(cc,'-g0','-Wno-override-module','-c',inputs/'server.ll','-o','app.o')
with (out/'wire.o').open('wb') as f: run('ar','p',inputs/'h2wire.cmod','unit.o',stdout=f)
objects=[]
for source in (out/'wire.o',out/'app.o',prefix/'lib/standard.o',prefix/'lib/platform.o'):
    dest=out/(source.stem+'.wrap.o')
    syms=('malloc','calloc','realloc','free','clyth_failed')
    # Rename undefined uses only; the actual platform definition remains callable by the wrapper.
    undefined={line.split()[-1] for line in run('nm','-u',source,capture_output=True,text=True).stdout.splitlines()}
    args=[arg for x in syms if x in undefined for arg in ('--redefine-sym',x+'=audit_'+('failed' if x=='clyth_failed' else x))]
    run('objcopy',*args,source,dest); objects.append(dest)
run(cc,'-g0','-Wl,--gc-sections',*objects,Path(__file__).with_name('profile-alloc.c').resolve(),'-o','server-audit')
with (out/'symbols.txt').open('w') as f:run('nm','-n','server-audit',stdout=f)
