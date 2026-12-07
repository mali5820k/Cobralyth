# SPDX-FileCopyrightText: 2022 Muhammad H. Ali (mali5820k)
# SPDX-License-Identifier: MIT
"""Side-by-side direct-value and transactional-index representation experiment."""
import json
import os
import random
import statistics
import subprocess
from audit import AREA, SRC, env, run
from measure import KINDS, LANES
from notices import attach

def main():
    combined=AREA/'handles.rs'
    combined.write_bytes((SRC/'rust.rs').read_bytes()+(SRC/'handles.rs').read_bytes())
    run('rustc','--edition','2021','--crate-type','staticlib','-C','opt-level=2',combined,'--extern','glidesort='+str(AREA/'libglidesort.rlib'),'-o',AREA/'libhandles.a')
    run('g++','-std=c++20','-O2','-DHANDLE_CONTROL',SRC/'native.cpp',AREA/'libhandles.a','-ldl','-lpthread','-lm','-o',AREA/'handles')
    attach(AREA/'handles',True)
    os.sched_setaffinity(0,{min(os.sched_getaffinity(0))})
    rows=[]
    for seed in [173,541]:
        rng=random.Random(seed)
        for shape in ['full','duplicates','runs','organ-pipe']:
            cwd=AREA/f'inputs/{seed}/16384/{shape}'
            for k in [1,2]:
                choices=[(a,exe,i) for i,a in enumerate(LANES[:3]) for exe in ['native','handles']]
                for block in range(5):
                    rng.shuffle(choices)
                    for a,exe,i in choices:
                        text=subprocess.check_output([AREA/exe,str(k),str(i),'4'],env=env,cwd=cwd,text=True)
                        samples=list(map(int,text.split()));assert len(samples)==4
                        rows.append(dict(seed=seed,shape=shape,kind=KINDS[k],lane=a,layout=exe,block=block,ns=samples))
    (AREA/'handles.json').write_text(json.dumps(rows,separators=(',',':'))+'\n')
if __name__=='__main__':main()
