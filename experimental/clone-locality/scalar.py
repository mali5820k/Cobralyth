# SPDX-FileCopyrightText: 2022 Muhammad H. Ali (mali5820k)
# SPDX-License-Identifier: MIT
"""Use the pinned scalar Map and Set workload for the same native providers."""
import argparse
import json
import os
import random
import resource
import subprocess
from pathlib import Path
from compare import PROVIDERS, WORK, ROOT, SDK, HERE, OUT, sha, run

CASES=('dense-16384','random-16384','stride256-16384','same-low16-16384','same-home-folded-512')
PHASES=('map.insert','map.replace','map.hit','map.miss','map.erase','set.insert','set.hit','set.miss','set.erase')
KEYS=ROOT/'.build/storage-proof/storage-projection-confirm-20261128'
def prepare(lanes):
    study=ROOT/'experimental/table-study'
    for lane in lanes:
        exe=WORK/(lane+'-scalar')
        if lane not in PROVIDERS:
            cli=SDK if lane=='production' else WORK/(lane+'-sdk')
            run(cli/'bin/clythc','build',study/'workload.clyth','-o',exe)
            continue
        original=(study/'native.cpp').read_text()
        a=original.index('#if PROVIDER');b=original.index('int main()',a)
        s=original[:a]+'#include "providers.hpp"\n'+original[b:]
        s=s.replace('#if PROVIDER != 4','#if 1').replace('#if PROVIDER != 3','#if 1').replace('Map map;','Map<int32_t,int32_t> map;').replace('Set set;','ScalarSet set;')
        s=s.replace('assign(keys[i],i);','assign(keys[i],int(i));')
        src=exe.with_suffix('.cpp');src.write_text(s)
        if lane=='absl':
            project=WORK/'absl-project'
            run('cmake','-S',project,'-B',project/'obj')
            run('cmake','--build',project/'obj','-j4','--target',exe.name)
        else:
            run('g++','-O2','-DNDEBUG','-std=c++20','-DPROVIDER='+str(PROVIDERS.index(lane)),'-I',HERE,'-I',ROOT/'.build/http-portfolio/deps/usr/include','-I',ROOT/'.build/table-study/upstream','-I',WORK/'emhash-e7c21567a8b28130c9ba290829f4220a50337877/include',src,'-o',exe)
def measure(lanes,id,seed,blocks):
    path=OUT/(id+'.json')
    if path.exists():raise FileExistsError(path)
    rng=random.Random(seed);os.sched_setaffinity(0,{2});rows=[];failed={}
    resource.setrlimit(resource.RLIMIT_CORE,(0,0))
    jobs=[(l,c) for l in lanes for c in CASES]
    for block in range(blocks+1):
        rng.shuffle(jobs)
        for lane,c in jobs:
            if (lane,c) in failed:continue
            exe=WORK/(lane+'-scalar')
            try:
                p=subprocess.run([exe],cwd=KEYS/c,capture_output=True,timeout=10)
            except subprocess.TimeoutExpired:
                failed[lane,c]=dict(lane=lane,case=c,error='10 second process deadline');continue
            if p.returncode:
                failed[lane,c]=dict(lane=lane,case=c,exit=p.returncode,error=p.stderr.decode(errors='replace'));continue
            lines=p.stdout.splitlines()
            assert len(lines)==9
            n=int(c.split('-')[-1]);ns={}
            for k,line in zip(PHASES,lines):
                elapsed,total=map(int,line.split());assert elapsed>0 and total==n;ns[k]=elapsed/total
            rows.append(dict(lane=lane,case=c,block=block,nsPerOp=ns))
    with path.open('x') as out:json.dump(dict(cpu=2,seed=seed,blocks=blocks,warmup=0,inputs={c:sha(KEYS/c/'keys.bin') for c in CASES},executables={l:sha(WORK/(l+'-scalar')) for l in lanes},samples=rows,failed=list(failed.values())),out,separators=(',',':'))
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('action');p.add_argument('lanes',nargs='+');p.add_argument('--id');p.add_argument('--seed',type=int,default=7235);p.add_argument('--blocks',type=int,default=11);a=p.parse_args()
    if a.action=='prepare':prepare(a.lanes)
    else:measure(a.lanes,a.id,a.seed,a.blocks)
