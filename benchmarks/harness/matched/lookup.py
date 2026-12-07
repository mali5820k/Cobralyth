# SPDX-FileCopyrightText: 2022 Muhammad H. Ali (mali5820k)
# SPDX-License-Identifier: MIT
"""Time matched hit, mixed and missing integer lookups with public default-on-miss semantics."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import statistics
import subprocess

args = argparse.ArgumentParser()
args.add_argument("compiler", type=Path)
args.add_argument("output", type=Path)
args.add_argument("--pairs", type=int, default=12)
args.add_argument("--cpu", type=int, default=min(os.sched_getaffinity(0)))
options = args.parse_args()
if options.pairs < 3 or options.cpu not in os.sched_getaffinity(0):
    args.error("choose an available CPU and at least three pairs")
cli = options.compiler.resolve(strict=True)
release = cli.parents[1]
root = Path(__file__).resolve().parents[3]
c_source = root/'benchmarks/c/matched'
clyth_source = root/'benchmarks/clyth/matched'
out = options.output.resolve()
out.mkdir(parents=True, exist_ok=True)
area = out/".build/clythc"
area.mkdir(parents=True, exist_ok=True)
env = dict(os.environ, TMPDIR=str(out), ZIG_LOCAL_CACHE_DIR=str(area/"zig-local"),
           ZIG_GLOBAL_CACHE_DIR=str(area/"zig-global"), CLYTH_ZIG=str(next(release.glob("zig/*/*/zig"))),
           CLYTH_ZIG_TARGET=os.uname().machine+"-linux-musl", CLYTH_ZIG_STATIC="1", CLYTH_PRODUCTION_LTO="off")
commands = []
def build(*argv):
    commands.append(list(map(str,argv)))
    subprocess.run(argv, cwd=out, env=env, check=True)

cc = release/"libexec/zig-c.sh"
build(cli,"build",clyth_source/'lookup.clyth',"--emit-llvm","lookup.ll","-o","clyth")
build(cc,"-O2","-g0","-s","-ffunction-sections","-fdata-sections","-Wl,--gc-sections",
      "-I"+str(root/"third-party/cc"),"-I"+str(root/"third-party/rapidhash"),c_source/'lookup-reference.c',"-o","cc")
os.sched_setaffinity(0,{options.cpu})
expected = {}
n = 16384
for kind in ("map","set"):
    for name,offset in [("hit",0),("half",n//2),("miss",n)]:
        hits = n-offset
        total = hits if kind=="set" else (1+n+offset)*hits//2
        expected[kind+"."+name] = (n*32,total*32)
samples=[]
for trial in range(-1,options.pairs):
    for label in (("cc","clyth") if trial%2==0 else ("clyth","cc")):
        seen = {}
        for row in subprocess.check_output([out/label],cwd=out,env=env,text=True).splitlines():
            name,ns,count,total = row.split()
            if name in seen or int(ns)<=0:
                raise RuntimeError(row)
            seen[name] = (int(count),int(total))
            if trial>=0:
                samples.append(dict(pair=trial,program=label,phase=name,ns=int(ns),operations=int(count)))
        if seen!=expected:
            raise ValueError(f"{label} lookup results differ: {seen}")
summaries = {}
for name in expected:
    values={label:statistics.median(r["ns"]/r["operations"] for r in samples
                                    if r["phase"]==name and r["program"]==label) for label in ("cc","clyth")}
    values["ratio"]=values["clyth"]/values["cc"]
    summaries[name]=values
    print(f'{name:10s} {values["clyth"]:.3f} / {values["cc"]:.3f} ns/op   {values["ratio"]:.3f}x')
inputs=[cli,release/"libexec/frontend",release/"lib/platform.o",release/"lib/standard.o",*(release/"lib").glob("allocator.o"),
        clyth_source/'lookup.clyth',c_source/'lookup-reference.c',root/"third-party/cc/cc.h",root/"third-party/rapidhash/rapidhash.h",
        out/"lookup.ll",out/"clyth",out/"cc"]
with (out/"results.json").open("w") as f:
    json.dump(dict(commands=commands,cpu=options.cpu,pairs=options.pairs,warmup_pairs=1,checks=expected,
                   summary=summaries,measurements=samples,hashes={str(p):hashlib.sha256(p.read_bytes()).hexdigest() for p in inputs}),
              f,indent=2)
    f.write("\n")
