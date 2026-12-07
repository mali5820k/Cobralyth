# SPDX-FileCopyrightText: 2022 Muhammad H. Ali (mali5820k)
# SPDX-License-Identifier: MIT
"""Verify native lifecycle fixtures, private self-rebuilds and partial-clone failures."""
import argparse
import gzip
import importlib.util
import json
import os
import random
import re
import subprocess
import sys
from pathlib import Path

HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[1]
WORK=ROOT/'.build/clone-locality'
OUT=ROOT/'benchmarks/results/experiments/clone-locality-2026-11-29'
SDK=ROOT/'dist/releases/clyth-v1.0.0-860b7c05f937629bbb70b3a2236f9c5c416c5d4769b9f5ccf9db28dbc4accc3d'
os.environ.update(CLYTH_TABLE_WORK=str(WORK),CLYTH_TABLE_BASE=str(SDK),TMPDIR=str(WORK/'tmp'),ZIG_GLOBAL_CACHE_DIR=str(ROOT/'.build/clythc/zig-global'),ZIG_LOCAL_CACHE_DIR=str(ROOT/'.build/clythc/zig-local'))
study=ROOT/'experimental/table-study'
sys.path.insert(0,str(study))
spec=importlib.util.spec_from_file_location('native_checks',study/'qualify.py')
checks=importlib.util.module_from_spec(spec);spec.loader.exec_module(checks)

def focused(lane,receipts,extra_sources=()):
    sdk=WORK/(lane+'-sdk');(sdk/'tmp').mkdir(exist_ok=True)
    checks.qualify(lane,sealed_grouped=True)
    raw=(WORK/('qualification-'+lane)/'qualification.json').read_bytes()
    (receipts/('gates-'+lane+'.json.gz')).write_bytes(gzip.compress(raw,mtime=0))
    prefix=WORK/('qualification-'+lane);audit={}
    cases=['clone-prefix','dense-ownership']
    if lane in ('packed','direct','partitioned'):cases.append('packed-lifecycle')
    if lane in ('direct','partitioned'):cases.append('resize-hash')
    sources=[(HERE if case in ('packed-lifecycle','resize-hash') else ROOT/'experimental/probe-reuse')/(case+'.clyth') for case in cases]
    for src in [*sources,*extra_sources]:
        case=src.stem
        ir=prefix/(case+'.ll'); exe=prefix/case
        def run(*args):return subprocess.run(args,check=True,capture_output=True)
        run(sdk/'bin/clythc','build',src,'--emit-llvm',ir,'-o',exe);run(exe)
        cc=sdk/'libexec/zig-c.sh';o=exe.with_suffix('.o');run(cc,'-c','-g0',ir,'-o',o)
        renamed=[]
        for obj in (o,sdk/'lib/platform.o',sdk/'lib/standard.o'):
            dest=prefix/(obj.stem+'.fail.o')
            run('objcopy',*[a for n in ('malloc','realloc','calloc','free') for a in ('--redefine-sym',n+'=provider_'+n)],obj,dest);renamed.append(dest)
        binary=exe.with_suffix('.audit')
        run(cc,*renamed,ROOT/'experimental/containers/controls/allocation-audit.c',sdk/'lib/allocator.o','-g0','-Wl,--gc-sections','-o',binary)
        ordinals=[0];rows=[];audit[case]=rows
        for i in ordinals:
            proc=subprocess.run([binary],env=os.environ|{'PROVIDER_FAIL_AT':str(i)},capture_output=True,text=True)
            match=re.search(r'PROVIDER_ALLOC attempts=(\d+) peak=(\d+) live=(\d+) bytes=(\d+)',proc.stderr)
            if not match or proc.returncode!=int(i!=0) or match.groups()[2:]!=('0','0'):raise ValueError((lane,case,i,proc.stderr))
            rows.append([i,proc.returncode,*map(int,match.groups())])
            if not i:
                n=int(match[1])
                if n<1000:ordinals.extend(range(1,n+1))
                else:ordinals.extend(sorted({1,2,n-1,n,*random.Random(91831).sample(range(3,n-1),80)}))
    (receipts/('failure-'+lane+'.json.gz')).write_bytes(gzip.compress(json.dumps(audit).encode(),mtime=0))

if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('lanes',nargs='+')
    parser.add_argument('--receipt-dir',type=Path,default=WORK/'replayed-gates')
    args=parser.parse_args()
    if args.receipt_dir.resolve()==OUT.resolve():raise ValueError('Use a new directory for repeated qualification.')
    args.receipt_dir.mkdir(parents=True,exist_ok=True)
    for lane in args.lanes:focused(lane,args.receipt_dir)
