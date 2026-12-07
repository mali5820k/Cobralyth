# SPDX-FileCopyrightText: 2022 Muhammad H. Ali (mali5820k)
# SPDX-License-Identifier: MIT
"""Build and batch paired storage-preservation tests. No comprehensive-suite workloads."""
import argparse
import hashlib
import json
import os
import random
import subprocess
import sys
import time
from pathlib import Path
from candidate import BASE, ROOT, WORK
from table import fused_client
os.environ.update(CLYTH_TABLE_WORK=str(WORK),CLYTH_TABLE_BASE=str(BASE),TMPDIR=str(WORK/'tmp'),
                  ZIG_GLOBAL_CACHE_DIR=str(ROOT/'.build/clythc/zig-global'),ZIG_LOCAL_CACHE_DIR=str(ROOT/'.build/clythc/zig-local'))
sys.path.insert(0,str(ROOT/'experimental/table-study'))
from layout_apps import prepare_corpus
from run import run as scalar, digest, RESULTS
from family_profile import profile
STUDY=ROOT/'experimental/table-study'
LANES=('current','proof','table','rows')
CPP=('libstdcxx','boost')
CASES=('dense-16384','random-16384','same-low16-16384','stride256-16384','random-65536','same-home-high-512','same-home-folded-512','same-home-rapidhash-512')
def sdk(lane): return BASE if lane=='current' else WORK/(lane+'-sdk')
def prepare(boost,final):
    source=prepare_corpus()
    assert digest(source)==digest(ROOT/'.build/group-final/families.clyth') if (ROOT/'.build/group-final/families.clyth').exists() else True
    assert digest(boost/'boost/unordered/detail/foa/core.hpp')=='b7cbe1da71b8879658945233faaca48935d45d07be5925f77aefe19d297b76da'
    fused=WORK/'fused.clyth';fused.write_text(fused_client(source.read_text()))
    for i,lane in enumerate(CPP):
        if final and (WORK/(lane+"-app")).exists() and (WORK/("native-"+str(i))).exists():continue
        for case,name in [('native.cpp','native-'+str(i)),('application.cpp',lane+'-app')]:
            subprocess.run(['g++','-O2','-DNDEBUG','-std=c++20','-I',boost,'-DPROVIDER='+str(i),STUDY/case,'-o',WORK/name],check=True)
    for lane in LANES:
        if final and lane=='current' and (WORK/'current-records.opt.ll').exists():continue
        for suffix,src in [('',STUDY/'workload.clyth'),('-records',ROOT/'benchmarks/clyth/matched/record-large.clyth'),('-app',source),('-iter',STUDY/'traverse.clyth'),('-fused',fused)]:
            if suffix=='-fused' and lane!='table':continue
            exe=WORK/(lane+suffix);ir=exe.with_suffix('.ll')
            subprocess.run([sdk(lane)/'bin/clythc','build',src,'--emit-llvm',ir,'-o',exe],check=True)
            if suffix in ('','-records'):
                for flags,ext in [(['-emit-llvm'],'.opt.ll'),([],'.s')]:
                    subprocess.run([sdk(lane)/'libexec/zig-c.sh','-O2','-S','-g0',*flags,ir,'-o',exe.with_suffix(ext)],check=True)
    if final:return
    for suffix in ('-app','-fused'):
        profile(sdk('table'),WORK/('table'+suffix+'.ll'),WORK,WORK/('count'+suffix))

def measure(args):
    args.extra_distributions=True;args.subset=CASES
    output=RESULTS/(args.id+'-application.json')
    if output.exists():raise FileExistsError(output)
    scalar(args,{**{'clyth-'+k:k for k in LANES},'boost-flat':'native-1','libstdcxx':'native-0'})
    jobs=[]
    for k in (*LANES,*CPP):
        for op in ('records','families','iteration'):
            if k in CPP:cmd=[WORK/(k+'-app'),op]
            else:cmd=[WORK/(k+{'records':'-records','families':'-app','iteration':'-iter'}[op])]
            jobs.append((k,op,cmd))
    if not args.final:jobs.append(('table-explicit','families',[WORK/'table-fused']))
    oracle=(WORK/'expected-index').read_bytes()
    rng=random.Random(args.seed+1);records=[]
    for block in range(args.reps+1):
        rng.shuffle(jobs)
        for k,op,cmd in jobs:
            start=time.monotonic_ns()
            p=subprocess.run(cmd,cwd=WORK,capture_output=True,check=True)
            elapsed=time.monotonic_ns()-start
            phases={}
            if op=='families':assert p.stdout==oracle
            else:
                size=262144 if op=='records' else 65536
                for line in p.stdout.decode().splitlines():
                    case,ns,n,check=line.split()
                    assert int(ns)>0 and int(check)==size and int(n)==size*(2 if case=='mixed' else 1)
                    phases[case]=int(ns)/int(n)
                assert len(phases)==(7 if op=='records' else 2)
            records.append(dict(block=block,lane=k,workload=op,wallNs=elapsed,nsPerOp=phases))
    rss={}
    for k,op,cmd in jobs:
        t=WORK/'rss';subprocess.run(['/usr/bin/time','-f','%M','-o',t,*cmd],cwd=WORK,stdout=subprocess.DEVNULL,check=True)
        rss[k+'/'+op]=int(t.read_text())
    output.write_text(json.dumps(dict(id=args.id,cpu=args.cpu,seed=args.seed+1,warmupBlocks=1,blocks=args.reps,
        binarySha256={cmd[0].name:digest(cmd[0]) for _,_,cmd in jobs},corpus=digest(WORK/'source-index.input'),
        oracle=digest(WORK/'expected-index'),rssKiB=rss,records=records),separators=(',',':'))+'\n')
if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('--final',action='store_true');parser.add_argument('--isolate',action='store_true');sub=parser.add_subparsers(dest='action',required=True)
    sub.add_parser('prepare').add_argument('--boost',type=Path,default=ROOT/'.build/http-portfolio/deps/usr/include')
    b=sub.add_parser('measure');b.add_argument('--id',required=True);b.add_argument('--cpu',type=int,default=2)
    b.add_argument('--seed',type=int,required=True);b.add_argument('--reps',type=int,required=True)
    a=parser.parse_args()
    if a.final:LANES=('current','frame-set','frame-tags','set-only')
    if a.isolate:a.final=True;LANES=('current','stable')
    if a.action=='prepare':prepare(a.boost,a.final)
    else:measure(a)
