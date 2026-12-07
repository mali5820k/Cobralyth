# SPDX-FileCopyrightText: 2022 Muhammad H. Ali (mali5820k)
# SPDX-License-Identifier: MIT
"""Check ordinary public API workloads on two sealed compilers and original native controls."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import random
import statistics
import subprocess
import sys
import time

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/'benchmarks/harness'))
from run import checksum,search_data

def sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('old',type=Path);p.add_argument('new',type=Path);p.add_argument('out',type=Path)
    p.add_argument('--build-only',action='store_true')
    p.add_argument('--peer',type=Path,help='additional isolated Clyth compiler to compare in the same blocks')
    p.add_argument('--case',choices=['map.replace','string.counted_search','string.find','array.sort'],action='append')
    p.add_argument('--warmups',type=int,default=4)
    p.add_argument('--iterations',type=int,default=16)
    p.add_argument('--report',default='results.json')
    a=p.parse_args()
    if a.warmups<0 or a.iterations<1:p.error('invalid warmup or iteration count')
    if Path(a.report).name!=a.report:p.error('report must be a filename')
    out=a.out.resolve();out.mkdir(exist_ok=True,parents=True)
    cpu=min(os.sched_getaffinity(0));os.sched_setaffinity(0,{cpu})
    src=ROOT/'benchmarks/clyth/collections.clyth'
    bins={k:out/k for k in ('old','new','c','cpp','rust')}
    sources={};commands=[]
    compilers={'old':a.old.resolve(),'new':a.new.resolve()}
    if a.peer:
        compilers['peer']=a.peer.resolve();bins['peer']=out/'peer'
    for lane,comp in compilers.items():
        commands.append([str(comp),'build',str(src),'--emit-llvm',str(out/(lane+'.ll')),'-o',str(bins[lane])])
        sources[lane]=sha(src)
    for k,tool,ext,flags in [('c',str(a.old.resolve().parents[1]/'libexec/zig-c.sh'),'c',['-O2','-g0']),('cpp','g++','cpp',['-std=c++20','-O2','-DNDEBUG']),('rust','rustc','rs',['--edition=2021','-C','opt-level=2'])]:
        inp=ROOT/f'benchmarks/{k}/collections.{ext}';sources[k]=sha(inp)
        cmd=[tool,*flags,str(inp),'-o',str(bins[k])]
        if k=='c':cmd+=['-I'+str(ROOT/'third-party/cc'),'-I'+str(ROOT/'third-party/rapidhash')]
        commands.append(cmd)
    out_manifest=out/'inputs.json'
    if a.build_only or not out_manifest.exists():
        tmp=out/'tmp';tmp.mkdir(exist_ok=True)
        sdk=a.old.resolve().parents[1]
        zig=next((sdk/'zig/x86_64-linux').glob('*/zig'))
        env=os.environ|dict(TMPDIR=str(tmp),CLYTH_ZIG=str(zig),
            ZIG_GLOBAL_CACHE_DIR=str(tmp/'zig-global'),ZIG_LOCAL_CACHE_DIR=str(tmp/'zig-local'))
        for cmd in commands:subprocess.run(cmd,check=True,cwd=ROOT,env=env)
        out_manifest.write_text(json.dumps(dict(inputs=sources,hashes={k:sha(exe) for k,exe in bins.items()},commands=commands),indent=2)+'\n')
    if a.build_only:return
    inputs=json.loads(out_manifest.read_text())
    if inputs['hashes']!={k:sha(exe) for k,exe in bins.items()} or inputs['inputs']!=sources or inputs['commands']!=commands:raise ValueError('benchmark input changed')
    rows=[];summary=[];started=time.monotonic(); n=16384; repeats=a.warmups+a.iterations
    for seed in (173,621):
        rng=random.Random(seed)
        for name,data in zip(('haystack','hit','miss'),search_data(seed)):(out/(name+'.bin')).write_bytes(data)
        for case,op,native in [('map.replace',4,['cpp','c']),('string.counted_search',16,['cpp']),('string.find',6,['c']),('array.sort',8,['rust','cpp'])]:
            if a.case and case not in a.case:continue
            expected=checksum(case,n,seed);(out/'case.input').write_text(f'{op} {n} {seed} {repeats}\n')
            med={k:[] for k in [*compilers,*native]}
            for b in range(9):
                order=list(med);rng.shuffle(order)
                for k in order:
                    text=subprocess.check_output([bins[k]],cwd=out,text=True,timeout=12)
                    obs=[list(map(int,s.split())) for s in text.splitlines()]
                    if len(obs)!=repeats or not all(x[1:]==[n,expected] for x in obs):raise ValueError((case,k,obs[:4]))
                    samples=[x[0] for x in obs];med[k].append(statistics.median(samples[a.warmups:])/n)
                    rows.append(dict(seed=seed,case=case,lane=k,block=b,n=n,ns=samples,checksum=expected))
            summary.append(dict(seed=seed,case=case,ns={k:statistics.median(v) for k,v in med.items()},
                paired_new_old=statistics.median(a/b for a,b in zip(med['new'],med['old']))))
    (out/a.report).write_text(json.dumps(dict(warmups=a.warmups,repetitions=repeats,blocks=9,cpu=cpu,elapsed=time.monotonic()-started,inputs=inputs,summary=summary,raw=rows),separators=(',',':'))+'\n')
    print(json.dumps(summary,indent=2))
if __name__=='__main__':main()
