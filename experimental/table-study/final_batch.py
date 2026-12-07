# SPDX-FileCopyrightText: 2022 Muhammad H. Ali (mali5820k)
# SPDX-License-Identifier: MIT
"""Run the final matched scalar, managed, traversal and concordance controls."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import random
import re
import subprocess
import time
from build import WORK, SDK, ROOT, HERE
from run import run, digest, RESULTS
from layout_apps import prepare_corpus

KIND=("production","split","reverse","linear","compact","spread")
NATIVE=("libstdcxx","boost")
APPLICATION=KIND+("sequenced",)+NATIVE
CASES=("dense-16384","random-16384","same-low16-16384","stride256-16384","dense-24576",
       "random-24576","random-65536","same-home-high-512","same-home-folded-512","same-home-rapidhash-512")


def sdk(name):
    return SDK if name=="production" else WORK/(name+"-sdk")


def prepare(boost):
    assert digest(boost/"boost/unordered/detail/foa/core.hpp")=="b7cbe1da71b8879658945233faaca48935d45d07be5925f77aefe19d297b76da"
    WORK.mkdir(parents=True,exist_ok=True)
    prepare_corpus()
    expected={}
    for m in re.finditer(rb'[A-Za-z_][A-Za-z_0-9]*',(WORK/'source-index.input').read_bytes()):
        key=re.sub(rb'[0-9]',b'#',m[0].lower())
        item=expected.setdefault(key,[m[0],0]);item[1]+=1
    assert (WORK/'expected-index').read_bytes()==b''.join(w+b' '+str(n).encode()+b'\n' for w,n in expected.values())
    for provider in (0,1):
        subprocess.run(["g++","-O2","-DNDEBUG","-std=c++20","-I",boost,f"-DPROVIDER={provider}",HERE/"native.cpp","-o",WORK/f"native-{provider}"],check=True)
    for name in APPLICATION+("balanced",):
        if name in NATIVE:
            subprocess.run(["g++","-O2","-std=c++20","-I",boost,f"-DPROVIDER={int(name=='boost')}",HERE/"application.cpp","-o",WORK/(name+"-app")],check=True)
            continue
        cli=sdk(name)/"bin/clythc"
        subprocess.run([cli,"build",WORK/"families.clyth","--emit-llvm",WORK/(name+"-family.ll"),"-o",WORK/(name+"-app")],check=True)
        if name!="sequenced":
            subprocess.run([cli,"build",HERE/"workload.clyth","-o",WORK/name],check=True)
            subprocess.run([cli,"build",ROOT/"benchmarks/clyth/matched/record-large.clyth","-o",WORK/("managed-"+name)],check=True)
            subprocess.run([cli,"build",HERE/"traverse.clyth","-o",WORK/(name+"-iter")],check=True)


def execute(args):
    kinds=KIND if not args.selection else ("production","split","linear","balanced")
    apps=kinds+("sequenced",)+NATIVE
    args.extra_distributions=True
    args.subset=CASES+("same-home-spread-512","random-128","random-2048")
    run(args,{**{"clyth-"+k:k for k in kinds},"boost-flat":"native-1","libstdcxx":"native-0"})
    raw=RESULTS/(args.id+"-portfolio.json")
    if raw.exists():raise FileExistsError(raw)
    rng=random.Random(args.seed+1)
    target=(WORK/"expected-index").read_bytes()
    records=[];binaries={}
    jobs=[(lane,case) for lane in apps for case in ("families","iteration","records") if lane!="sequenced" or case=="families"]
    cmds={}
    for lane,case in jobs:
        if lane in NATIVE:cmd=[WORK/(lane+"-app"),case]
        elif case=="families":cmd=[WORK/(lane+"-app")]
        elif case=="iteration":cmd=[WORK/(lane+"-iter")]
        else:cmd=[WORK/("managed-"+lane)]
        cmds[lane,case]=cmd;binaries[cmd[0].name]=digest(cmd[0])
    for block in range(args.reps+1):
        rng.shuffle(jobs)
        for lane,case in jobs:
            with (WORK/"out").open('wb') as stdout, (WORK/"err").open('wb') as stderr:
                start=time.monotonic_ns()
                child=subprocess.Popen(cmds[lane,case],cwd=WORK,stdout=stdout,stderr=stderr)
                _,status,usage=os.wait4(child.pid,0);elapsed=time.monotonic_ns()-start
                child.returncode=os.waitstatus_to_exitcode(status)
            if child.returncode:raise RuntimeError((lane,case,(WORK/"err").read_bytes()))
            out=(WORK/"out").read_bytes()
            phases={}
            if case=="families":
                assert out==target
            else:
                for line in out.decode().splitlines():
                    op,ns,n,check=line.split()
                    length=65536 if case=="iteration" else 262144
                    assert int(check)==length and int(n)==length*(2 if op=="mixed" else 1) and int(ns)>0
                    phases[op]=int(ns)/int(n)
                assert len(phases)==(2 if case=="iteration" else 7)
            records.append(dict(lane=lane,case=case,block=block,wallNs=elapsed,phasesNsPerOp=phases,
                                wait4RssKiB=usage.ru_maxrss))
    # A fresh exec of GNU time isolates the measured child's RSS from the
    # Python coordinator's inherited high-water mark on Linux.
    rss=[]
    for block in range(3):
        rng.shuffle(jobs)
        for lane,case in jobs:
            p=WORK/'maxrss'
            subprocess.run(['/usr/bin/time','-f','%M','-o',p,*cmds[lane,case]],cwd=WORK,check=True,stdout=subprocess.DEVNULL)
            rss.append(dict(lane=lane,case=case,block=block,KiB=int(p.read_text())))
    raw.write_text(json.dumps(dict(id=args.id,cpu=args.cpu,warmupBlocks=1,reps=args.reps,seed=args.seed+1,sha256=binaries,
        corpus=digest(WORK/'source-index.input'),oracle=digest(WORK/'expected-index'),source={p.name:digest(p) for p in
        (HERE/'traverse.clyth',HERE/'application.cpp',WORK/'families.clyth',ROOT/'benchmarks/clyth/matched/record-large.clyth')},
        records=records,rss=rss),separators=(',',':'))+'\n')


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    sub=p.add_subparsers(dest='action',required=True)
    prep=sub.add_parser('prepare')
    prep.add_argument('--boost',type=Path,default=ROOT/'.build/http-portfolio/deps/usr/include')
    bench=sub.add_parser('measure')
    bench.add_argument('--selection',action='store_true')
    bench.add_argument('--id',required=True)
    bench.add_argument('--reps',type=int,required=True)
    bench.add_argument('--cpu',type=int,default=2)
    bench.add_argument('--seed',type=int,required=True)
    a=p.parse_args()
    if a.action=='prepare':prepare(a.boost)
    else:execute(a)
