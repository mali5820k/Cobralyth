# SPDX-FileCopyrightText: 2022 Muhammad H. Ali (mali5820k)
# SPDX-License-Identifier: MIT
"""Measure RSS independently of Python's inherited high-water mark."""
import json
import os
import random
import subprocess
from pathlib import Path
from build import ROOT,WORK

def measure(cpu,input_run,run_id):
    os.sched_setaffinity(0,{cpu})
    # GNU time is a small, already-exec'd native parent when it forks the actual
    # workload. This removes the Python test-data generator as the child's RSS floor.
    cases={"scalar-random-65536":WORK/input_run/"random-65536","managed-262144":WORK}
    lanes={"cc":"cc","scalar":"fold","group":"group","high":"high"}
    rng=random.Random(198351);rows=[];rss=WORK/"rss.txt"
    for block in range(3):
        jobs=[(c,l) for c in cases for l in lanes];rng.shuffle(jobs)
        for case,lane in jobs:
            binary=WORK/(("managed-"+lane) if case.startswith("managed") else lanes[lane])
            subprocess.run(["/usr/bin/time","-f","%M","-o",rss,binary],cwd=cases[case],stdout=subprocess.DEVNULL,check=True)
            v=int(rss.read_text().strip());assert v>0
            rows.append(dict(block=block,workload=case,lane=lane,wholeProcessPeakRssKiB=v))
    p=ROOT/"benchmarks/results/experimental-providers"/(run_id+".json")
    if p.exists():raise SystemExit("immutable memory receipt exists")
    p.write_text(json.dumps(dict(cpu=cpu,collection="GNU time 1.9 ru_maxrss of child launched from the small time executable; independent execution, input decoding included; supersedes raw Python process high-water fields",rows=rows),indent=2)+"\n")
if __name__=="__main__":
    import argparse
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("--cpu",type=int,default=2);p.add_argument("--input-run",default="table-high-screen-20261128");p.add_argument("--id",default="table-memory-20261128");
    args=p.parse_args();measure(args.cpu,args.input_run,args.id)
