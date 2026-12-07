# SPDX-FileCopyrightText: 2022 Muhammad H. Ali (mali5820k)
# SPDX-License-Identifier: MIT
"""Focused table comparison. Build controls first. Run on one otherwise idle core."""
import argparse
import collections
import hashlib
import json
import os
import platform
import random
import resource
import statistics
import struct
import subprocess
import time
from pathlib import Path

HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[1]
AREA=Path(os.environ.get("CLYTH_TABLE_WORK",ROOT/".build/table-study")).resolve()
RESULTS=ROOT/"benchmarks/results/experimental-providers"
OPS="map.insert map.replace map.hit map.miss map.erase set.insert set.hit set.miss set.erase".split()
MASK=(1<<64)-1
S0=10067880064238660809
S1=5418857496715711651
PHI=11400714819323198485

def mix(a,b):
    product=a*b
    return ((product>>64)^product)&MASK

def rapid(x):
    seed=mix(S1,S0)^8
    prod=((x&0xffffffff)^S0)*((x>>32)^seed)
    return mix((prod&MASK)^seed,(prod>>64)^S0^8)

def folded(x):
    return mix(x,PHI)

def sign64(x):
    return (x if x < 1<<31 else x-(1<<32))&MASK

def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()

def inputs(folder, extra=False):
    rng=random.Random(546213)
    cases={}
    # The power-of-two CC directory uses a 75% growth threshold.
    for n in (16384,24576,65536):
        for kind in ("dense","random","stride256","negative","same-low16"):
            if n!=16384 and kind not in ("dense","random"):
                continue
            if kind=="random":
                vals=rng.sample(range(1<<32),2*n)
            elif kind=="dense":
                vals=list(range(2*n))
            elif kind=="negative":
                vals=[(0xffffffff-i) for i in range(2*n)]
            elif kind=="stride256":
                vals=[i*256 for i in range(2*n)]
            elif kind=="same-low16":
                vals=[i*65536+17 for i in range(2*n)]
            hits,miss=vals[:n],vals[n:]
            rng.shuffle(hits);rng.shuffle(miss)
            cases[f"{kind}-{n}"]=(hits,miss)
    for name,h in (("folded",folded),("rapidhash",rapid),("high",lambda x:folded(x)>>54)):
        n=512; hits=[]; x=0
        while len(hits)<n:
            if h(x)&1023==0:hits.append(x)
            x+=1
        miss=list(range(x,x+n));rng.shuffle(hits);rng.shuffle(miss)
        cases[f"same-home-{name}-{n}"]=(hits,miss)
    if extra:
        # Exercise the new position function on its own collision family too.
        n=512; hits=[]; x=0
        while len(hits)<n:
            mixed=folded(x)
            if ((mixed ^ (mixed<<32)) & MASK)>>54==0: hits.append(x)
            x+=1
        misses=list(range(x,x+n)); rng.shuffle(hits);rng.shuffle(misses)
        cases["same-home-spread-512"]=(hits,misses)
        for n in (128,2048):
            words=rng.sample(range(1<<32),2*n)
            cases[f"random-{n}"]=(words[:n],words[n:])
    records={}
    for name,(hits,miss) in cases.items():
        n=len(hits)
        assert len(set(hits+miss))==2*n
        capacity=8
        while n*4>capacity*3:capacity*=2
        quality={}
        for ident,h in (("rapidhash",rapid),("folded",folded),("identity",lambda x:x)):
            homes=collections.Counter(h(sign64(x))&(capacity-1) for x in hits)
            quality[ident]={"distinctHomes":len(homes),"nonHomeKeys":n-len(homes),"maxKeysAtOneHome":max(homes.values())}
        highhomes=collections.Counter((folded(sign64(x))*capacity)>>64 for x in hits)
        quality["folded-high"]={"distinctHomes":len(highhomes),"nonHomeKeys":n-len(highhomes),"maxKeysAtOneHome":max(highhomes.values())}
        path=folder/name/"keys.bin";path.parent.mkdir(exist_ok=True,parents=True)
        path.write_bytes(struct.pack(f"<{2*n}I",*(hits+miss)))
        records[name]={"count":n,"sha256":digest(path),"ccCapacity":capacity,"homeDistribution":quality}
    return records

def run(args, lanes_override=None):
    os.sched_setaffinity(0,{args.cpu})
    output=RESULTS/(args.id+".json")
    if output.exists():raise SystemExit(f"Immutable receipt already exists: {output}")
    folder=AREA/args.id
    folder.mkdir(exist_ok=False)
    cases=inputs(folder,getattr(args,"extra_distributions",False))
    lanes={"clyth-cc":"cc","clyth-fold":"fold","libstdcxx":"native-0","boost-flat":"native-1",
           "unordered-dense":"native-2","emilib2-map":"native-3","emilib2-set":"native-4","rust-std":"rust",
           "hashbrown-fold":"hashbrown"}
    if lanes_override is not None:
        lanes=lanes_override
    order=random.Random(args.seed)
    report={"schemaVersion":1,"id":args.id,"cpu":args.cpu,"machine":platform.uname()._asdict(),
            "repetitions":args.reps,"warmupBlocks":1,"orderSeed":args.seed,
            "inputSeed":546213,"inputs":cases,"sha256":{k:digest(AREA/v) for k,v in lanes.items()},
            "compilerVersions":{k:subprocess.check_output(v,text=True).strip() for k,v in
                 {"c++":["g++","--version"],"rust":["rustc","-vV"],"clyth":[ROOT/"dist/clythc","--print-identity"]}.items()},
            "workloadSources":{f:digest(HERE/f) for f in ("workload.clyth","native.cpp","native.rs","scalar.clyth","run.py")},
            "methods":"Native defaults, same predecoded int32 keys and mapped int32 values; no reserve. Times inside process, excluding input decoding and validation. Each process times nine successive phases once. First complete shuffled block excluded. RSS is full child process high-water, including input loading. No cache flushing. Native controls use host libc, Clyth uses musl/mimalloc. emilib2 separates Map and Set executables because headers conflict.",
            "records":[],"rejections":[]}
    if args.subset:
        cases={k:cases[k] for k in args.subset}
    rejected=set()
    for block in range(args.reps+1):
        jobs=[(case,lane) for case in cases for lane in lanes];order.shuffle(jobs)
        for case,lane in jobs:
            if (case,lane) in rejected: continue
            path=AREA/lanes[lane];folder_case=folder/case
            with (folder/"stdout").open("w") as out,(folder/"stderr").open("w") as err:
                proc=subprocess.Popen([path],cwd=folder_case,stdout=out,stderr=err)
                _,status,usage=os.wait4(proc.pid,0)
                proc.returncode=os.waitstatus_to_exitcode(status)
            if proc.returncode!=0:
                failure=dict(case=case,lane=lane,block=block,exit=proc.returncode,stderr=(folder/"stderr").read_text())
                if lane.startswith("clyth"):raise ValueError(failure)
                report["rejections"].append(failure);rejected.add((case,lane))
                print("Rejected failing control",failure,flush=True)
                continue
            data=[list(map(int,line.split())) for line in (folder/"stdout").read_text().splitlines()]
            ops=OPS[:5] if lane=="emilib2-map" else OPS[5:] if lane=="emilib2-set" else OPS
            if len(data)!=len(ops) or any(n!=cases[case]["count"] or ns<=0 for ns,n in data):raise ValueError((case,lane,data))
            report["records"].append(dict(block=block,case=case,lane=lane,ns={k:p[0] for k,p in zip(ops,data)},peakRssKiB=usage.ru_maxrss))
        (folder/"partial.json").write_text(json.dumps(report))
        print(f"Finished block {block}/{args.reps}",flush=True)
    output.write_text(json.dumps(report,separators=(",",":"))+"\n")
    print(output)

if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--cpu",type=int,required=True);p.add_argument("--id",required=True)
    p.add_argument("--seed",type=int,default=82047);p.add_argument("--reps",type=int,default=7)
    p.add_argument("--subset",nargs="+")
    run(p.parse_args())
