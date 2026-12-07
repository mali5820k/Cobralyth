# SPDX-FileCopyrightText: 2022 Muhammad H. Ali (mali5820k)
# SPDX-License-Identifier: MIT
"""Interleave original inputs and independently seeded confirmation panels on one CPU."""
import argparse
import json
import os
import random
import subprocess
import sys
from pathlib import Path

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent/'clone-locality'))
import compare
sys.path.insert(0,str(HERE.parent/"clone-locality"))
import legacy
import report
import scalar
from compare import ROOT, SDK, WORK, run, sha

CANDIDATES=('ordered','ordered-leaf','column','column-leaf','column-shared')
OUT=ROOT/'benchmarks/results/experiments/ordered-clone-2026-11-29'

def transition(lanes, dest):
    rows=[]
    rng=random.Random(277913)
    for b in range(16):
        jobs=list(lanes); rng.shuffle(jobs)
        for lane in jobs:
            p=run(WORK/(lane+'-transition'),capture_output=True,text=True)
            vals={}
            for line in p.stdout.splitlines():
                k,ns,n=line.split()
                assert int(n)=={'first':1,'following':512,'snapshot':65536}[k] and int(ns)>0
                vals[k]=int(ns)/int(n)
            assert len(vals)==3
            rows.append(dict(lane=lane,case='structural-transition',block=b,nsPerOp=vals))
    with (dest/'transition.json').open('x') as f:
        json.dump(dict(cpu=2,blocks=15,warmupBlock=0,seed=277913,source=sha(HERE/'transition.clyth'),
                       executables={l:sha(WORK/(l+'-transition')) for l in lanes},samples=rows),f)

def main(dest,action):
    dest.mkdir(exist_ok=True,parents=True)
    compare.OUT=legacy.OUT=report.OUT=scalar.OUT=dest
    local=['production',*CANDIDATES]
    os.sched_setaffinity(0,{2})
    if action=='prepare':
        for lane in local:
            sdk=SDK if lane=='production' else WORK/(lane+'-sdk')
            run(sdk/'bin/clythc','build',HERE/'transition.clyth','-o',WORK/(lane+'-transition'))
    if action=='measure':
        screen=['production','partitioned','std',*CANDIDATES]
        compare.measure(screen,'distributions',11,37113)
        legacy.measure(screen,'records',24173,11)
        transition(local,dest)
    if action=='confirm':
        panel=['production','std','column-leaf','column-shared','ordered-leaf']
        compare.measure(panel,'confirm-distributions',15,718921)
        legacy.measure(panel,'confirm-records',795113,15)
        scalar.measure(['production','column-shared','std','boost-flat'],'scalar',13781,7)
    if action=='report':report.write()

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('action',choices=['prepare','measure','confirm','report'])
    p.add_argument('--out',type=Path,default=OUT);a=p.parse_args();main(a.out,a.action)
