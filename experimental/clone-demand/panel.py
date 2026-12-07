# SPDX-FileCopyrightText: 2022 Muhammad H. Ali (mali5820k)
# SPDX-License-Identifier: MIT
"""Interleave actual independent-copy sites on frozen keys; retain unfiltered samples."""
import argparse
import hashlib
import json
import os
import random
import re
from pathlib import Path
from recipes import BASE, GATE, GATHER, INVERSE, HERE, ROOT, SDK, WORK, run
import sys
sys.path.insert(0,str(HERE.parent/"clone-locality"))
import legacy

AREA=ROOT/'.build/clone-demand'
OUT=Path(os.environ.get('CLYTH_CLONE_OUTPUT',ROOT/'benchmarks/results/experiments/clone-demand')).resolve()
CASES=('upper32','stride256','shuffled','random64')
LANES=('production',BASE,GATE,GATHER)
def digest(path):return hashlib.sha256(path.read_bytes()).hexdigest()
def sdk(lane):return SDK if lane=='production' else WORK/(lane+'-sdk')
def source(use):
    src=(WORK/'production-fixed.clyth').read_text()
    start=src.index('    i=0; int32 hits=0;',src.index('sample("copy"'))
    end=src.index('    i=0; t=monotonicNanos();\n    while (i<n) { item.id=cast<int64>(n+i)')
    if use=='read':return src[:end]+'    if(hits!=n) {return 1;} return 0;\n}\n'
    if use=='cold':return src[:start]+'    if(copy.size()!=n) {return 1;} return 0;\n}\n'
    raise ValueError(use)
def prepare(lanes):
    AREA.mkdir(exist_ok=True); OUT.mkdir(exist_ok=True,parents=True)
    for use in ('read','cold'):
        path=AREA/(use+'.clyth');path.write_text(source(use))
        for lane in lanes:
            exe=AREA/(lane+'-'+use)
            run(sdk(lane)/'bin/clythc','build',path,'--emit-llvm',exe.with_suffix('.ll'),'-o',exe)
    legacy.prepare([lane for lane in lanes if lane not in ("production",BASE)])
    path=HERE/'contract.clyth';out={}
    for lane in lanes:
        if lane in ("production",BASE):continue
        exe=AREA/(lane+'-contract');ir=exe.with_suffix('.ll')
        run(sdk(lane)/'bin/clythc','build',path,'--emit-llvm',ir,'-o',exe);run(exe)
        calls={}
        for name in ('full','scalarObservation','singleRead','tinyLoop','guardedRead','earlyExit','changedBound','sameKey'):
            bodies=re.findall(r'^define [^\n]*?@(?:f|k\.(?:status|result|value))\.'+name+r'\([^\n]*\).*?^}',ir.read_text(),re.M|re.S)
            kinds=re.findall(r'call ptr @f\.Map\.[^\n(]*\.(intrinsic_LocalLayoutCopy|deepCopy)\(',''.join(bodies))
            assert kinds==(['intrinsic_LocalLayoutCopy'] if name=='full' else ['deepCopy']),(name,kinds)
            calls[name]=kinds[0]
        out[lane]=dict(calls=calls,llvm=digest(ir),elf=digest(exe),source=digest(path))
    (OUT/('calls-'+('-'.join(lanes))+'.json')).write_text(json.dumps(out,indent=2)+'\n')
def measure(label,seed,blocks,lanes):
    os.sched_setaffinity(0,{2});rng=random.Random(seed);samples=[]
    jobs=[(l,c,u) for l in lanes for c in CASES for u in ('cold','read')]
    for block in range(blocks+1):
        rng.shuffle(jobs)
        for lane,case,use in jobs:
            p=run(AREA/(lane+'-'+use),cwd=WORK/case,text=True,capture_output=True)
            phases={}
            for line in p.stdout.splitlines():
                k,ns,count,hits=line.split();assert int(count)==int(hits)==65536
                phases[k]=int(ns)/int(count)
            assert set(phases)==({'insert','copy'} if use=='cold' else {'insert','copy','sequence','permutation'})
            samples.append(dict(lane=lane,case=case,use=use,block=block,nsPerRow=phases))
    with (OUT/(label+'.json')).open('x') as f:
        json.dump(dict(cpu=2,blocks=blocks,warmupBlock=0,seed=seed,inputs={c:digest(WORK/c/'keys64.bin') for c in CASES},
                       source={u:digest(AREA/(u+'.clyth')) for u in ('cold','read')},binaries={l+'-'+u:digest(AREA/(l+'-'+u)) for l in lanes for u in ('cold','read')},samples=samples),f)
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('action',choices=['prepare','screen','inverse','confirm']);p.add_argument('lanes',nargs='*');a=p.parse_args()
    if a.action=='prepare':prepare(a.lanes or LANES)
    else:
        lanes=a.lanes or LANES
        measure(a.action,18139 if a.action=='screen' else 91673,11 if a.action=='screen' else 15,lanes)
        legacy.OUT=OUT
        legacy.measure([*lanes,'std'],a.action+'-records',63177 if a.action=='screen' else 91881,7 if a.action=='screen' else 11)
