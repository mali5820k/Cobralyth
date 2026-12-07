# SPDX-FileCopyrightText: 2022 Muhammad H. Ali (mali5820k)
# SPDX-License-Identifier: MIT
"""Managed copies for identical signed key bytes, including full-width and high-bit-only keys."""
import argparse
import json
import os
import random
import struct
import subprocess
from pathlib import Path
from build import ROOT, BASE, HERE, WORK, run
from measure import digest, RESULTS

LANES=('public','std','boost','tile4','tile8','tile16','stream','pages')
CASES=('sequential','random64','stride256','upper32','same-home')
MASK=(1<<64)-1

def prepare(lanes):
    for lane in lanes:
        exe=WORK/(lane+'-distribution')
        if lane in ('std','boost'):
            run('g++','-O2','-DNDEBUG','-std=c++20','-DPROVIDER='+str(int(lane=='boost')),
                '-I',ROOT/'.build/http-portfolio/deps/usr/include',HERE/'managed-distribution.cpp','-o',exe)
        else:
            sdk=BASE if lane=='public' else WORK/(lane+'-sdk')
            run(sdk/'bin/clythc','build',HERE/'managed-distribution.clyth','--emit-llvm',exe.with_suffix('.ll'),'-o',exe)
    for case in CASES:
        rng=random.Random(251447);n=512 if case=='same-home' else 65536
        values=[]
        i=0
        while len(values)<n:
            if case=='random64':key=rng.getrandbits(64)
            elif case=='stride256':key=i*256
            elif case=='upper32':key=(i<<32)|0x800000000000000a
            elif case=='same-home':
                key=i;product=i*11400714819323198485; i+=1
                if (((product&MASK)^(product>>64))>>58)!=0:continue
                values.append(key);continue
            else:key=i
            values.append(key);i+=1
        assert len(set(values))==n
        folder=WORK/'managed-keys'/case;folder.mkdir(exist_ok=True,parents=True)
        (folder/'keys64.bin').write_bytes(struct.pack('<'+'Q'*n,*values))

def measure(a):
    os.sched_setaffinity(0,{a.cpu});rng=random.Random(a.seed)
    dst=RESULTS/(a.id+'.json')
    if dst.exists():raise FileExistsError(dst)
    samples=[];jobs=[(l,c) for l in a.lanes for c in CASES]
    for b in range(a.blocks+1):
        rng.shuffle(jobs)
        for lane,case in jobs:
            p=subprocess.run([WORK/(lane+'-distribution')],cwd=WORK/'managed-keys'/case,capture_output=True,check=True)
            phases={}
            n=512 if case=='same-home' else 65536
            for line in p.stdout.decode().splitlines():
                k,ns,count,oracle=line.split()
                assert int(ns)>0 and int(oracle)==int(count)==(n-1 if k=='erase' else n)
                phases[k]=int(ns)/int(count)
            assert len(phases)==6
            samples.append(dict(block=b,lane=lane,case=case,phaseNsPerOp=phases))
        print(a.id,b,flush=True)
    with dst.open('x') as f:
        json.dump(dict(id=a.id,seed=a.seed,cpu=a.cpu,blocks=a.blocks,warmupBlocks=1,
            executables={l:digest(WORK/(l+'-distribution')) for l in a.lanes},
            inputs={c:digest(WORK/'managed-keys'/c/'keys64.bin') for c in CASES},samples=samples),f,separators=(',',':'))
        f.write('\n')
if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('action',choices=['prepare','measure'])
    p.add_argument('--lanes',nargs='+',default=LANES);p.add_argument('--id')
    p.add_argument('--seed',type=int);p.add_argument('--cpu',type=int,default=2);p.add_argument('--blocks',type=int,default=11)
    a=p.parse_args()
    if a.action=='prepare':prepare(a.lanes)
    else:measure(a)
