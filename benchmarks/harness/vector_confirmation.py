# SPDX-FileCopyrightText: 2022 Muhammad H. Ali (mali5820k)
# SPDX-License-Identifier: MIT
"""Confirm a Vector lowering using the original complete-lifecycle applications."""
import argparse
import os
import random
import subprocess
from pathlib import Path

from common import BENCH, ROOT, atomic_json, digest, environment

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--baseline',type=Path,required=True)
    p.add_argument('--candidate',type=Path,default=ROOT/'dist/clythc')
    p.add_argument('--output',type=Path,required=True)
    p.add_argument('--cpu',type=int,default=min(os.sched_getaffinity(0)))
    p.add_argument('--duration',type=int,default=30)
    p.add_argument('--blocks',type=int,default=3)
    a=p.parse_args();out=a.output.resolve()
    if out.exists() or not 1<=a.duration<600 or a.blocks<1 or a.cpu not in os.sched_getaffinity(0):p.error('choose a fresh output directory, available CPU and valid duration')
    out.mkdir(parents=True)
    env=environment()
    source=BENCH/'clyth/lifecycle/vector.clyth'
    commands={
      'baseline':[a.baseline.resolve(),'build',source,'--emit-llvm',out/'baseline.ll'],
      'candidate':[a.candidate.resolve(),'build',source,'--emit-llvm',out/'candidate.ll'],
      'cpp':['g++','-std=c++20','-O2','-DNDEBUG',BENCH/'cpp/lifecycle/vector.cpp'],
      'rust':['rustc','--edition=2021','-C','opt-level=2',BENCH/'rust/lifecycle/vector.rs']}
    receipts={}
    for lane,cmd in commands.items():
        binary=out/lane;cmd=[*cmd,'-o',binary]
        subprocess.run(cmd,env=env,cwd=out,check=True)
        receipts[lane]=dict(argv=list(map(str,cmd)),sha256=digest(binary))
    atomic_json(out/'binaries.json',receipts)
    rows=[]
    for block in range(a.blocks):
        order=list(commands);random.Random(521+block).shuffle(order)
        for lane in order:
            output=subprocess.check_output(['taskset','-c',str(a.cpu),out/lane,str(a.duration+1)],cwd=out,env=env,text=True)
            bins=[list(map(int,line.split())) for line in output.splitlines()]
            if len(bins)!=a.duration+1 or any(len(row)!=257 or sum(row[1:])<=0 for row in bins):
                raise ValueError('incomplete lifecycle result: '+lane)
            count=sum(sum(row[1:]) for row in bins[1:])
            dt=bins[-1][0]-bins[0][0]
            rows.append(dict(lane=lane,block=block,cpu=a.cpu,sha256=receipts[lane]['sha256'],
                operations=count,elapsed_ns=dt,rate=count*1e9/dt))
            atomic_json(out/'measurements.json',rows)
            print(block,lane,round(rows[-1]['rate']),flush=True)
if __name__=='__main__':main()
