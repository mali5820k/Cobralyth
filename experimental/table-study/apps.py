# SPDX-FileCopyrightText: 2022 Muhammad H. Ali (mali5820k)
# SPDX-License-Identifier: MIT
"""Build the selected Clyth reference and three private comparison binaries."""
import argparse
import os
import subprocess
from build import ROOT,SDK,WORK,HERE

def run(addressed=False,positioned=False,prefetched=False,layout=None):
    tmp=WORK/"tmp";tmp.mkdir(parents=True,exist_ok=True)
    env=dict(os.environ,TMPDIR=str(tmp),ZIG_GLOBAL_CACHE_DIR=str(ROOT/".build/clythc/zig-global"),
             ZIG_LOCAL_CACHE_DIR=str(ROOT/".build/clythc/zig-local"))
    lanes=(("cc",SDK,"cc"),("scalar",WORK/"scalar-sdk","fold"),
                               ("group",WORK/"group-sdk","group"),("high",WORK/"high-sdk","high"))
    if addressed:
        lanes=(("production",SDK,"production"),("group",WORK/"group-sdk","group"),
               ("addressed",WORK/"addressed-sdk","addressed"))
    if positioned:
        lanes=(("production",SDK,"production"),("positioned",WORK/"positioned-sdk","positioned"))
    if prefetched:lanes=(("prefetched",WORK/"prefetched-sdk","prefetched"),)
    if layout:lanes=((layout,WORK/(layout+"-sdk"),layout),)
    for lane,folder,binary in lanes:
        for src,name in ((HERE/"workload.clyth",binary),(ROOT/"benchmarks/clyth/matched/record-large.clyth","managed-"+lane)):
            subprocess.run([folder/"bin/clythc","build",src,"-o",WORK/name,"--emit-llvm",WORK/(name+".ll")],cwd=ROOT,env=env,check=True)

if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--addressed",action="store_true")
    parser.add_argument("--positioned",action="store_true")
    parser.add_argument("--prefetched",action="store_true")
    parser.add_argument("--layout",choices=["split","cluster","reverse","linear","compact","spread","balanced","sequenced"])
    args=parser.parse_args();run(args.addressed,args.positioned,args.prefetched,args.layout)
