# SPDX-FileCopyrightText: 2022 Muhammad H. Ali (mali5820k)
# SPDX-License-Identifier: MIT
"""Compare use-set admission with unconditional compact storage, including actual new-key insertion."""
import argparse
import json
import os
import random
from statistics import median
from measure import OUT, HERE, WORK, SDK, sha, run, compare, legacy, report
from measure import transition
from pathlib import Path

def readonly(dest,lanes):
    rows=[]
    src=WORK/'ordered-readonly.clyth'
    original=(WORK/'production-fixed.clyth').read_text()
    s=original[:original.index('    i=0; t=monotonicNanos();\n    while (i<n) { item.id=cast<int64>(n+i)')]+'''
    return hits==n ? 0 : 1;
}
'''
    s=s.replace('return hits==n ? 0 : 1;','if (hits!=n) { return 1; } return 0;')
    src.write_text(s)
    for lane in lanes:
        sdk=SDK if lane=='production' else WORK/(lane+'-sdk')
        run(sdk/'bin/clythc','build',src,'--emit-llvm',WORK/(lane+'-readonly.ll'),'-o',WORK/(lane+'-readonly'))
    jobs=[(l,c) for l in lanes for c in ('upper32','random64','shuffled','stride256')];rng=random.Random(219371)
    for b in range(16):
        rng.shuffle(jobs)
        for lane,case in jobs:
            p=run(WORK/(lane+'-readonly'),cwd=WORK/case,capture_output=True,text=True)
            phase={}
            for line in p.stdout.splitlines():
                op,ns,count,hits=line.split()
                assert int(count)==int(hits)==65536
                phase[op]=int(ns)/65536
            assert set(phase)=={'insert','copy','sequence','permutation'}
            rows.append(dict(lane=lane,case=case,block=b,nsPerOp=phase))
    with (dest/'scoped-readonly.json').open('x') as f:
        json.dump(dict(warmupBlock=0,blocks=15,cpu=2,seed=219371,source=sha(src),executables={l:sha(WORK/(l+'-readonly')) for l in lanes},inputs={c:sha(WORK/c/'keys64.bin') for _,c in jobs},samples=rows),f)

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--out',type=Path,default=OUT);dest=p.parse_args().out;dest.mkdir(exist_ok=True,parents=True)
    os.sched_setaffinity(0,{2});compare.OUT=legacy.OUT=report.OUT=dest
    panel=['production','std','column-leaf','column-scoped']
    sdk=WORK/'column-scoped-sdk'
    run(sdk/'bin/clythc','build',HERE/'transition.clyth','--emit-llvm',WORK/'column-scoped-transition.ll','-o',WORK/'column-scoped-transition')
    # The transition experiment has its own independent selection receipt.
    sub=dest/'scoped';sub.mkdir(exist_ok=True)
    transition(['production','column-leaf','column-scoped'],sub)
    for panelid,seed in [('scoped-screen',490237),('scoped-confirm',615791)]:
        compare.measure(panel,panelid+'-distributions',15,seed)
        legacy.measure(panel,panelid+'-records',seed+13,15)
    readonly(dest,['production','column-leaf','column-scoped'])
    report.write()
    report.OUT=sub;report.write()
