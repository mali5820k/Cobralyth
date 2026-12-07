# SPDX-FileCopyrightText: 2022 Muhammad H. Ali (mali5820k)
# SPDX-License-Identifier: MIT
"""Measure forward-list operations common to the three pinned controls and the public Clyth List."""
import argparse
import json
import os
import random
import subprocess
from pathlib import Path
from build import HERE, ROOT, QUALIFIED, sha
from measure import toolchain

def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('output',type=Path)
    ap.add_argument('--samples',type=int,default=15)
    ap.add_argument('--cpu',type=int,default=min(os.sched_getaffinity(0)))
    a=ap.parse_args()
    out=a.output.resolve()
    out.mkdir(parents=True,exist_ok=True)
    env=toolchain()
    native=HERE/'controls/list.c'
    source=HERE/'tests/list-workload.clyth'
    cmds={}
    for lane in ('cc','stc','mlib','clyth'):
        if lane=='clyth':
            cmd=[QUALIFIED/'bin/clythc','build',source,'-o',out/lane,'--emit-llvm',out/'list.ll']
        else:
            cmd=[QUALIFIED/'libexec/zig-c.sh','-O2','-g0','-DNDEBUG','-DUSE_'+lane.upper(),
                 *['-I'+str(ROOT/'third-party'/s) for s in ('cc','experimental/mlib','experimental/stc/include')],native,'-o',out/lane]
        cmds[lane]=list(map(str,cmd))
        subprocess.run(cmd,env=env,cwd=out,check=True)
    rows=[];rng=random.Random(511)
    for size_index,n in enumerate((1024,65536)):
        for op,case in enumerate(('append','prepend','walk','clone_check_drop','clear'),1):
            (out/'list.bin').write_bytes(bytes([op,size_index]))
            for block in range(a.samples+1):
                order=list(cmds);rng.shuffle(order)
                for i,lane in enumerate(order):
                    args=[] if lane=='clyth' else [str(op),str(n)]
                    r=subprocess.check_output(['taskset','-c',str(a.cpu),out/lane,*args],cwd=out,text=True)
                    ns,ops=map(int,r.split())
                    if ops!=n or ns<=0:raise ValueError((case,lane,r))
                    rows.append(dict(case=case,size=n,block=block,position=i,lane=lane,ns=ns,ops=n))
    result=dict(release=QUALIFIED.name,commands=cmds,cpu=a.cpu,rows=rows,sha256={l:sha(out/l) for l in cmds},
                sources={str(p.relative_to(ROOT)):sha(p) for p in (native,source,ROOT/'stdlib/collections/list.clyth',ROOT/'third-party/cc/cc.h',ROOT/'third-party/experimental/mlib/m-list.h',ROOT/'third-party/experimental/stc/include/stc/list.h')})
    (out/'receipt.json').write_text(json.dumps(result,indent=2)+'\n')
if __name__=='__main__':main()
