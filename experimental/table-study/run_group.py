# SPDX-FileCopyrightText: 2022 Muhammad H. Ali (mali5820k)
# SPDX-License-Identifier: MIT
"""Interleaved scalar and large managed validation of the native group15 port."""
import argparse
import json
import os
import random
import subprocess
from run import AREA, RESULTS, HERE, ROOT, digest, run

def managed(cpu,label,count,seed,kinds=("cc","scalar","group")):
    os.sched_setaffinity(0,{cpu})
    path=RESULTS/(label+"-managed.json")
    if path.exists():raise SystemExit("Immutable receipt already exists")
    bins={name:(AREA/"bounded/managed-positioned" if name=="bounded" else AREA/("managed-"+name)) for name in kinds}
    order=random.Random(seed);records=[]
    for block in range(count+1):
        sequence=list(bins);order.shuffle(sequence)
        for lane in sequence:
            with (AREA/"managed.out").open("w") as f, (AREA/"managed.err").open("w") as e:
                proc=subprocess.Popen([bins[lane]],stdout=f,stderr=e,cwd=AREA)
                _,status,usage=os.wait4(proc.pid,0)
                proc.returncode=os.waitstatus_to_exitcode(status)
            if proc.returncode:raise ValueError((lane,proc.returncode,(AREA/"managed.err").read_text()))
            data={}
            for line in (AREA/"managed.out").read_text().splitlines():
                op,ns,n,verified=line.split()
                assert int(n)==(524288 if op=="mixed" else 262144) and int(verified)==262144
                data[op]=dict(elapsedNs=int(ns),operations=int(n),checksum=int(verified))
            assert len(data)==7
            records.append(dict(lane=lane,block=block,peakRssKiB=usage.ru_maxrss,phases=data))
    path.write_text(json.dumps(dict(cpu=cpu,repetitions=count,warmupBlocks=1,orderSeed=seed,
        source="benchmarks/clyth/matched/record-large.clyth",sourceSha256=digest(ROOT/"benchmarks/clyth/matched/record-large.clyth"),
        bins={k:digest(v) for k,v in bins.items()},records=records),separators=(",",":"))+"\n")
    print(path)

if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("--cpu",type=int,required=True)
    p.add_argument("--id",required=True);p.add_argument("--seed",type=int,required=True);p.add_argument("--reps",type=int,default=5)
    p.add_argument("--layouts",action="store_true");p.add_argument("--subset",nargs="+");p.add_argument("--high",action="store_true");p.add_argument("--addressed",action="store_true");p.add_argument("--positioned",action="store_true");p.add_argument("--bounded",action="store_true");p.add_argument("--prefetched",action="store_true");a=p.parse_args()
    lanes={"clyth-cc":"cc","clyth-fold":"fold","clyth-group":"group","boost-flat":"native-1","libstdcxx":"native-0","hashbrown-fold":"hashbrown"}
    if a.layouts:
        kinds=("production","prefetched","split","cluster","reverse")
        run(a,{**{"clyth-"+name:name for name in kinds},"boost-flat":"native-1"})
        managed(a.cpu,a.id,a.reps,a.seed+1,kinds)
        raise SystemExit(0)
    if a.high:lanes["clyth-high"]="high"
    if a.positioned:
        lanes={"production":"production","group-address":"addressed","group-position":"positioned","boost-flat":"native-1"}
        candidates=["production","addressed","positioned"]
        for extra in ("bounded","prefetched"):
            if getattr(a,extra):
                lanes["group-"+extra]="bounded/positioned" if extra=="bounded" else extra
                candidates.append(extra)
        run(a,lanes)
        managed(a.cpu,a.id,a.reps,a.seed+1,candidates)
        raise SystemExit(0)
    if a.addressed:
        lanes={"production":"production","group-index":"group","group-address":"addressed","boost-flat":"native-1","libstdcxx":"native-0"}
        run(a,lanes)
        managed(a.cpu,a.id,a.reps,a.seed+1,("production","group","addressed"))
        raise SystemExit(0)
    run(a,lanes)
    managed(a.cpu,a.id,a.reps,a.seed+1, ("cc","scalar","group","high") if a.high else ("cc","scalar","group"))
