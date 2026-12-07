# SPDX-FileCopyrightText: 2022 Muhammad H. Ali (mali5820k)
# SPDX-License-Identifier: MIT
"""Independent diagnostic relinks. Never use PMU or address traces as timings."""
import argparse
import json
import os
import re
import subprocess
from pathlib import Path
from build import BASE, ROOT, WORK, HERE, run

REFERENCE=ROOT/'.build/storage-proof/storage-projection-confirm-20261128/same-low16-16384'
REC=('insert','copy','mixed','remove','map_insert','map_copy','map_get_copy')
SCALAR=('map.insert','map.replace','map.hit','map.miss','map.erase','set.insert','set.hit','set.miss','set.erase')
def diagnostics(lanes, case):
    folder=REFERENCE.parent/case
    os.sched_setaffinity(0,{2});receipt=WORK/('pmu.json' if case==REFERENCE.name else 'pmu-'+case+'.json');result=json.loads(receipt.read_bytes()) if receipt.exists() else {}
    for lane in lanes:
        sdk=BASE if lane=='public' else WORK/(lane+'-sdk')
        for op in ('scalar','records','permuted'):
            if case!=REFERENCE.name and op!='scalar':continue
            if lane.startswith('prior-') and op=='permuted':continue
            if lane in ('std','boost') and op=='scalar':continue
            dest=WORK/(lane+'-'+op+'-pmu')
            if lane in ('std','boost'):
                src=WORK/'permuted.cpp' if op=='permuted' else ROOT/'experimental/table-study/application.cpp'
                wrapper=WORK/'native-phase-counters.o'
                run('gcc','-O2','-DCXX_CLOCK','-c',HERE/'phase-counters.c','-o',wrapper)
                run('g++','-O2','-DNDEBUG','-std=c++20','-I',ROOT/'.build/http-portfolio/deps/usr/include',
                    '-DPROVIDER='+str(int(lane=='boost')),src,wrapper,'-Wl,--wrap=_ZNSt6chrono3_V212steady_clock3nowEv','-o',dest)
                cmd=[dest,'records']
            else:
                ir=WORK/(lane+'-'+op+'.ll')
                obj=dest.with_suffix('.o')
                run(sdk/'libexec/zig-c.sh','-c','-g0',ir,'-o',obj)
                run('objcopy','--redefine-sym','clyth_nativeMonotonicNanos=observe_timer',obj)
                run(sdk/'libexec/zig-c.sh',obj,HERE/'phase-counters.c',*(sdk/'lib'/f for f in ('platform.o','standard.o','allocator.o')),
                    '-g0','-s','-Wl,--gc-sections','-o',dest)
                cmd=[dest]
            rows=[]
            for _ in range(4):
                p=subprocess.run(cmd,cwd=folder,capture_output=True,text=True,check=True)
                marks=[[int(s) for s in line.split()[1:]] for line in p.stderr.splitlines() if line.startswith('PMU ')]
                pairs=zip(SCALAR,[(0,1),(1,2),(2,3),(3,4),(5,6),(6,7),(7,8),(8,9),(9,10)]) if op=='scalar' else zip(REC,[(2*i,2*i+1) for i in range(7)])
                assert len(marks)==(11 if op=='scalar' else 14),(lane,op,len(marks))
                sample={}
                for name,(a,b) in pairs:
                    delta=[y-x for x,y in zip(marks[a],marks[b])]
                    assert delta[1]>=0.98*delta[0] and delta[1]>0
                    n=int(case.split('-')[-1]) if op=='scalar' else 262144*(2 if name=='mixed' else 1)
                    sample[name]=dict(zip(('instructions','cycles','branches','branchMisses','cacheMisses'),[e/n for e in delta[2:]]))
                rows.append(sample)
            result[lane+'/'+op]=rows
            receipt.write_text(json.dumps(result,indent=2)+'\n')
if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--case',default=REFERENCE.name)
    parser.add_argument('lanes',nargs='+');args=parser.parse_args()
    diagnostics(args.lanes,args.case)
