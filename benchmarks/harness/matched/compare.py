# SPDX-FileCopyrightText: 2022 Muhammad H. Ali (mali5820k)
# SPDX-License-Identifier: MIT
"""Interleave two previously verified Clyth releases and their identical CC control."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import statistics
import subprocess

p=argparse.ArgumentParser()
p.add_argument("before",type=Path,help="first native_matrix.py result directory")
p.add_argument("after",type=Path,help="second native_matrix.py result directory")
p.add_argument("output",type=Path)
p.add_argument("--rounds",type=int,default=18,help="multiple of six, to balance all run orders")
args=p.parse_args()
if args.rounds<6 or args.rounds%6:
    p.error("rounds must be a positive multiple of six")
folders=[args.before.resolve(),args.after.resolve()]
before,after=[json.loads((d/'results.json').read_text()) for d in folders]
for field in ['cpu','cpu_model','zig','flags','host']:
    if before[field]!=after[field]: p.error(f"mismatched {field}")
def digest(file):
    with file.open('rb') as f:
        return hashlib.file_digest(f,'sha256').hexdigest()
bins=dict(before=folders[0]/'clyth',after=folders[1]/'clyth',cc=folders[1]/'cc')
for d,result in zip(folders,[before,after]):
    for name in ['clyth','cc']:
        if digest(d/name)!=result['hashes'][str(d/name)]: p.error(f"binary changed: {d/name}")
def common_inputs(rec):
    names={'workload.clyth','reference.c','cc.h','rapidhash.h','cc'}
    return {Path(k).name:v for k,v in rec['hashes'].items() if Path(k).name in names}
if common_inputs(before)!=common_inputs(after):
    p.error("workload, dependencies, or native CC control differ")
def expected(rec):
    return {r['phase']:(r['operations'],r['checksum']) for r in rec['measurements']}
checks=expected(before)
if checks!=expected(after): p.error("reference checksums differ")
import itertools
orders=list(itertools.permutations(bins))
samples=[]
os.sched_setaffinity(0,{before['cpu']})
for trial in range(-1,args.rounds):
    for program in orders[trial%len(orders)]:
        out=subprocess.check_output([bins[program]],text=True)
        seen={}
        for line in out.splitlines():
            phase,ns,ops,total=line.split(); ns,ops,total=int(ns),int(ops),int(total)
            if phase in seen or ns<=0: raise ValueError(line)
            seen[phase]=(ops,total)
            if trial>=0: samples.append(dict(round=trial,program=program,phase=phase,ns=ns,operations=ops))
        if seen!=checks: raise ValueError(f"unexpected workload result in round {trial} from {program}")
summary={}
for phase in checks:
    vals={key:[s['ns']/s['operations'] for s in samples if s['phase']==phase and s['program']==key] for key in bins}
    summary[phase]={k:statistics.median(v) for k,v in vals.items()}
    diffs=[(a/b-1)*100 for b,a in zip(vals['before'],vals['after'])]
    summary[phase]['median_paired_change_pct']=statistics.median(diffs)
    summary[phase]['faster_rounds']=sum(x<0 for x in diffs)
args.output.write_text(json.dumps(dict(compiler_runs=[str(d/'results.json') for d in folders],cpu=before['cpu'],
    hashes={k:digest(b) for k,b in bins.items()},rounds=args.rounds,orders=orders,measurements=samples,summary=summary),indent=2)+'\n')
for phase,s in summary.items():
    print(f"{phase:23s}{s['before']:8.2f}{s['after']:8.2f}{s['cc']:8.2f} ns/op   {s['median_paired_change_pct']:+.1f}%")
