# SPDX-FileCopyrightText: 2022 Muhammad H. Ali (mali5820k)
# SPDX-License-Identifier: MIT
"""Build application controls or measure the source concordance and separate Linux RSS."""
import argparse
import json
import os
from pathlib import Path
import random
import re
import subprocess
import time

from build import SDK, WORK, ROOT, campaign_source
from run import digest, RESULTS

LANES=("production","prefetched","split","cluster","reverse")

def sdk(lane):
    return SDK if lane=="production" else WORK/(lane+"-sdk")

def prepare_corpus():
    corpus=b'\n'.join(campaign_source(directory,name).encode() if directory==ROOT/'compiler/selfhost' else (directory/name).read_bytes()
                       for directory in (ROOT/"compiler/selfhost",ROOT/"packages/native/h2o")
                       for name in (directory/"sources.txt").read_text().splitlines())
    (WORK/"source-index.input").write_bytes(corpus)
    names={};counts={}
    for word in re.findall(rb"[A-Za-z_][A-Za-z_0-9]*",corpus):
        key=re.sub(rb"[0-9]",b"#",word.lower())
        names.setdefault(key,word); counts[key]=counts.get(key,0)+1
    (WORK/"expected-index").write_bytes(b"".join(w+b" "+str(counts[k]).encode()+b"\n" for k,w in names.items()))
    test=ROOT/"experimental/containers/tests"
    src=(test/"source-index.clyth").read_text()
    key="    string folded=spelling.lowercase();"
    assert src.count(key)==1
    app=WORK/"families.clyth"
    app.write_text(src.replace(key,(test/"identifier-family-key.clyth.in").read_text()))
    return app


def build():
    app=prepare_corpus()
    for lane in LANES:
        cli=sdk(lane)/"bin/clythc"
        out=WORK/("app-"+lane)
        out.mkdir(exist_ok=True)
        subprocess.run([cli,"build",app,"-o",out/"families"],check=True)
        subprocess.run([cli,"build-module",ROOT/"packages/native/h2o","--name","h2wire","-o",out/"h2wire.cmod"],check=True)
        subprocess.run([cli,"build",ROOT/"benchmarks/clyth/h2o/plaintext.clyth","--module","h2wire="+str(out/"h2wire.cmod"),"-o",out/"h2o"],check=True)
        notices=json.loads((out/"h2o.licenses.json").read_bytes())
        assert any(c["id"]=="tables-boost-unordered" for c in notices["components"])==(lane!="production")

def measure(args):
    out=RESULTS/(args.id+"-applications.json")
    if out.exists():raise ValueError("receipt exists: "+str(out))
    os.sched_setaffinity(0,{args.cpu})
    rng=random.Random(args.seed)
    expected=(WORK/"expected-index").read_bytes()
    rows=[];rss=[]
    binaries={name:WORK/("app-"+name)/"families" for name in LANES}
    for block in range(1+args.reps):
        order=list(LANES);rng.shuffle(order)
        for lane in order:
            start=time.monotonic_ns()
            run=subprocess.run([binaries[lane]],cwd=WORK,capture_output=True,check=True)
            elapsed=time.monotonic_ns()-start
            if run.stdout!=expected:raise ValueError("incorrect identifier concordance: "+lane)
            rows.append(dict(block=block,lane=lane,ns=elapsed))
    for block in range(3):
        order=[(lane,name) for lane in LANES for name in ("managed","scalar","identifiers")]
        rng.shuffle(order)
        for lane,name in order:
            folder=WORK;binary=binaries[lane]
            if name=="managed":binary=WORK/("managed-"+lane)
            if name=="scalar":
                binary=WORK/lane;folder=WORK/args.id/"random-65536"
            report=WORK/"peak-rss.txt"
            subprocess.run(["/usr/bin/time","-f","%M","-o",report,binary],cwd=folder,check=True,stdout=subprocess.DEVNULL)
            rss.append(dict(block=block,lane=lane,case=name,KiB=int(report.read_text().strip())))
    out.write_text(json.dumps(dict(cpu=args.cpu,seed=args.seed,repetitions=args.reps,
        method="Process wall time including startup, input, index, output and cleanup. Block zero is warmup. GNU time high-water RSS measured separately.",
        corpusSha256=digest(WORK/"source-index.input"),sourceSha256=digest(WORK/"families.clyth"),oracleSha256=digest(WORK/"expected-index"),
        families={k:digest(p) for k,p in binaries.items()},h2o={k:digest(p.with_name("h2o")) for k,p in binaries.items()},samples=rows,peakRSS=rss),indent=2)+'\n')
    print(out)

if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__);subs=parser.add_subparsers(dest="action",required=True)
    subs.add_parser("build")
    run=subs.add_parser("measure")
    run.add_argument("--id",required=True);run.add_argument("--cpu",type=int,default=2)
    run.add_argument("--seed",type=int,required=True);run.add_argument("--reps",type=int,default=9)
    args=parser.parse_args()
    if args.action=="build":build()
    else:measure(args)
