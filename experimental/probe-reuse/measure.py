# SPDX-FileCopyrightText: 2022 Muhammad H. Ali (mali5820k)
# SPDX-License-Identifier: MIT
"""Paired native comparisons. Existing receipts are immutable; block zero warms all lanes."""
import argparse
import hashlib
import json
import os
import platform
import random
import subprocess
import time
from pathlib import Path

from build import ROOT, WORK
from diagnostics import REC, SCALAR

CORPUS = ROOT / '.build/storage-proof'
KEYS = CORPUS / 'storage-projection-confirm-20261128'
RESULTS = ROOT / 'benchmarks/results/experimental-providers'
NATIVE = ('std', 'boost')
DISTRIBUTIONS = ('dense-16384', 'random-16384', 'same-low16-16384', 'stride256-16384',
                 'same-home-high-512', 'same-home-folded-512', 'same-home-rapidhash-512')
def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()

def jobs(integration=False, refined=False, portfolio=False, shipping=False, accounting=False):
    for case in (() if shipping else DISTRIBUTIONS):
        lanes=('public', *NATIVE, 'frame','tag','erase','write')
        if integration: lanes=('public', *NATIVE, 'write','selected')
        if refined: lanes=('public', *NATIVE,'selected','bit','steady')
        if portfolio: lanes=('public', *NATIVE, 'selected','sparse','portfolio')
        if accounting: lanes=('public', *NATIVE,'packed')
        for lane in lanes:
            yield case, lane, [WORK/(lane+'-scalar')], KEYS/case
    for workload, lanes in [('records', ('member','leaf','equal','order','journal','dense','indirect')),
                            ('permuted', ('order','journal','dense','indirect')),
                            ('families', ('fusion',))]:
        if integration:
            if workload=='permuted': continue
            lanes=('leaf','commit','selected') if workload=='records' else ('fusion','selected')
        if refined:
            if workload=='records': lanes=('journal','pages','selected','bit','steady')
            elif workload=='permuted': lanes=('journal','pages')
            else: lanes=('fusion','bit','steady')
        if portfolio:
            if workload=='records': lanes=('journal','stream','sparse','portfolio')
            elif workload=='permuted': lanes=('journal','stream','portfolio')
            else: lanes=('fusion','sparse','portfolio')
        if shipping:lanes=('shipping',)
        if accounting:lanes=('shipping','packed')
        for lane in ('public', *NATIVE, *lanes):
            if lane in NATIVE:
                executable = 'permuted' if workload=='permuted' else 'records'
                cmd = [WORK/(lane+'-'+executable),'families' if workload=='families' else 'records']
            else:
                executable = 'app' if workload=='families' else workload
                cmd = [WORK/(lane+'-'+executable)]
            yield workload,lane,cmd,CORPUS

def parse(case,data,oracle):
    if case=='families':
        if data != oracle: raise ValueError('identifier output differs from independent oracle')
        return {}
    lines=[line.split() for line in data.decode().splitlines()]
    phases={}
    if case in DISTRIBUTIONS:
        assert len(lines)==len(SCALAR)
        for name,(ns,n) in zip(SCALAR,lines):
            assert int(n)==int(case.split('-')[-1]) and int(ns)>0
            phases[name]=int(ns)/int(n)
    else:
        assert len(lines)==len(REC)
        for name,ns,n,checksum in lines:
            assert int(ns)>0 and int(checksum)==262144 and int(n)==262144*(2 if name=='mixed' else 1)
            phases[name]=int(ns)/int(n)
        assert set(phases)==set(REC)
    return phases

def measure(a):
    os.sched_setaffinity(0,{a.cpu})
    trials=list(jobs(a.integration,a.refined,a.portfolio,a.shipping,a.accounting))
    dst=RESULTS/(a.id+'.json')
    if dst.exists():raise FileExistsError(dst)
    rng=random.Random(a.seed)
    runs=[]
    receipt=dict(id=a.id,seed=a.seed,cpu=a.cpu,blocks=a.blocks,warmupBlocks=1,
        machine=platform.uname()._asdict(),method='One pinned process at a time. Shuffle all jobs each block. Process wall for concordance, internal monotonic timer for collection phases. RSS is wait4 child peak in KiB. No sample filtering.',
        oracle=digest(CORPUS/'expected-index'),corpus=digest(CORPUS/'source-index.input'),
        inputs={c:digest(KEYS/c/'keys.bin') for c in DISTRIBUTIONS},
        executables={cmd[0].name:digest(cmd[0]) for _,_,cmd,_ in trials},samples=runs)
    oracle=(CORPUS/'expected-index').read_bytes()
    for block in range(a.blocks+1):
        rng.shuffle(trials)
        for case,lane,cmd,folder in trials:
            with (WORK/'timing.stdout').open('w+b') as out,(WORK/'timing.stderr').open('w+b') as err:
                start=time.monotonic_ns()
                child=subprocess.Popen(cmd,cwd=folder,stdout=out,stderr=err)
                _,status,usage=os.wait4(child.pid,0)
                elapsed=time.monotonic_ns()-start
                child.returncode=os.waitstatus_to_exitcode(status)
                if child.returncode:
                    err.seek(0)
                    raise RuntimeError((lane,case,child.returncode,err.read()))
                out.seek(0)
                phases=parse(case,out.read(),oracle)
            runs.append(dict(case=case,lane=lane,block=block,wallNs=elapsed,
                             peakKiB=usage.ru_maxrss,phaseNsPerOp=phases))
        (WORK/(a.id+'-partial.json')).write_text(json.dumps(receipt)+'\n')
        print(f'{a.id} block {block}/{a.blocks}',flush=True)
    with dst.open('x') as f:json.dump(receipt,f,separators=(',',':'));f.write('\n')

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--id',required=True);p.add_argument('--seed',type=int,required=True)
    p.add_argument('--blocks',type=int,required=True);p.add_argument('--cpu',type=int,default=2)
    p.add_argument('--integration',action='store_true')
    p.add_argument('--refined',action='store_true')
    p.add_argument('--portfolio',action='store_true')
    p.add_argument('--shipping',action='store_true')
    p.add_argument('--accounting',action='store_true')
    measure(p.parse_args())
