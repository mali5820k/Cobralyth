# SPDX-FileCopyrightText: 2022 Muhammad H. Ali (mali5820k)
# SPDX-License-Identifier: MIT
"""Untimed heap scratch measurements and resource/exception tests on the built ports."""
import json
import os
from pathlib import Path
import re
import subprocess
from notices import attach
from measure import AREA, ROOT, KINDS, LANES, words, compiler

SRC=ROOT/'experimental/sorting'
SDK=compiler().parents[1]
CC=SDK/'libexec/zig-c.sh'
env=os.environ|{'TMPDIR':str(AREA/'tmp'),'ZIG_GLOBAL_CACHE_DIR':str(AREA/'cache'),'ZIG_LOCAL_CACHE_DIR':str(AREA/'zig-local')}
def run(*cmd,**kw): return subprocess.run(cmd,env=env,check=True,**kw)
def rename(src,out,mapping):
    run('objcopy',*[x for k,v in mapping.items() for x in ('--redefine-sym',f'{k}={v}')],src,out)
family=['malloc','calloc','realloc','free']
def scratch():
    run('clang','-O2','-c',SRC/'meter.c','-o',AREA/'meter.o')
    run('g++','-std=c++20','-O2','-DALLOCATION_AUDIT',SRC/'native.cpp',AREA/'meter.o',AREA/'quad.o',AREA/'librustsort.a',
        *['-Wl,--wrap='+x for x in family],'-ldl','-lpthread','-lm','-o',AREA/'native-audit')
    run(CC,'-DKITE','-O2','-c',SRC/'meter.c','-o',AREA/'kite-meter.o')
    for lane in ('ports','radix'):
        run(CC,'-c',AREA/(lane+'.ll'),'-o',AREA/(lane+'.o'))
        rename(AREA/(lane+'.o'),AREA/(lane+'-measured.o'),{x:'measured_'+x for x in family}|{'clyth_nativeMonotonicNanos':'measured_clock'})
        for name in ('standard','platform'):
            rename(SDK/f'lib/{name}.o',AREA/(name+'-measured.o'),{x:'measured_'+x for x in family})
        run(CC,AREA/(lane+'-measured.o'),AREA/'standard-measured.o',AREA/'platform-measured.o',AREA/'kite-meter.o',SDK/'lib/allocator.o','-o',AREA/(lane+'-audit'))
    attach(AREA/'native-audit',True)
    attach(AREA/'ports-audit',False)
    (AREA/'radix-audit.licenses.json').write_bytes((AREA/'radix.licenses.json').read_bytes())
    results=[]
    for n in [1024,16384]:
        for shape in ['full','sorted','duplicates','runs']:
            case=AREA/'inputs/173'/str(n)/shape
            for k,kind in enumerate(KINDS):
                choices=[(a,[AREA/'native-audit',str(k),str(i),'1'],0) for i,a in enumerate(LANES)]
                if not k:choices.append(('radix',[AREA/'radix-audit'],0))
                choices.extend((a,[AREA/'ports-audit'],m) for a,m in [('kite-ipn',1),('kite-drift',2),('kite-stable',3),('kite-glide',4),('adaptive-i32',5),('natural',6),('ordinal-ipn',7)] if (k and m!=5) or (not k and m not in (3,6,7)))
                for lane,cmd,m in choices:
                    (case/'config.bin').write_bytes(words([1,k,m]))
                    p=run(*cmd,cwd=case,capture_output=True,text=True)
                    calls,peak,remaining=map(int,re.fullmatch(r'METER (\d+) (\d+) (\d+)\s*',p.stderr).groups())
                    assert remaining==0
                    results.append(dict(size=n,shape=shape,kind=kind,lane=lane,allocations=calls,peak_requested_bytes=peak))
    (AREA/'allocations.json').write_text(json.dumps(results,indent=2)+'\n')
if __name__=='__main__':scratch()
