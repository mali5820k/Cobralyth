# SPDX-FileCopyrightText: 2022 Muhammad H. Ali (mali5820k)
# SPDX-License-Identifier: MIT
"""Matched managed record and Vector append lanes, including actual native upstream controls."""
import json
import random
import statistics
from pathlib import Path
from build import HERE,WORK,ROOT,QUALIFIED,build,sha
from diagnostics import CC,FLAGS,VENDOR,PUB
from validate import run
from notices import bundle


def extend():
    results={};rng=random.Random(1729)
    cpp=[CC,*FLAGS,"-s","-DNDEBUG","-Wl,--gc-sections",*["-I"+str(VENDOR/p) for p in
             ("cc","rapidhash","experimental/stc/include","experimental/mlib")]]
    for kind in ("managed","vector"):
        bins={}
        for name in (("stc","mlib-dict","mlib-oa","cc") if kind=="managed" else ("stc","mlib","cc")):
            if kind=="vector": driver=QUALIFIED/"bin/clythc" if name=="cc" else build("cc",False,name)
            else:driver=QUALIFIED/"bin/clythc" if name=="cc" else WORK/name/"bin/clythc"
            source=ROOT/"benchmarks/clyth/matched/record-large.clyth" if kind=="managed" else HERE/"tests/vector-workload.clyth"
            exe=WORK/f"{kind}-clyth-{name}"
            run(driver,"build",source,"-o",exe);bins["clyth-"+name]=exe
            exe=WORK/f"{kind}-native-{name}"
            source=HERE/"controls"/(kind+".c")
            option="-DUSE_"+dict(cc="CC",stc="STC",mlib="MLIB",**{"mlib-dict":"DICT","mlib-oa":"OA"})[name]
            if kind=="managed" and name=="cc":
                source=ROOT/"benchmarks/c/matched/record-large.c";option="-DINLINE_KEYS=1"
            run(*cpp,option,source,"-o",exe);bins["native-"+name]=exe
            ids={"mlib" if name.startswith("mlib") else name}
            if kind=="managed":ids.add("rapidhash")
            Path(str(exe)+".licenses.json").write_text(json.dumps(bundle(ids),indent=2)+"\n")
        for n in ((262144,) if kind=="managed" else (1024,262144)):
            (WORK/"size.bin").write_bytes(bytes([n!=1024]));expected=None;rows=[]
            for trial in range(10):
                lanes=list(bins);rng.shuffle(lanes)
                for pos,name in enumerate(lanes):
                    p=run("/usr/bin/time","-f","%M","-o",WORK/"sample.rss","taskset","-c","2",bins[name])
                    checks={}
                    for line in p.stdout.decode().splitlines():
                        words=line.split()
                        if kind=="managed": op=words.pop(0)
                        else:op="append"
                        t,count,check=map(int,words);checks[op]=(count,check)
                        rows.append(dict(trial=trial,warmup=trial==0,position=pos,lane=name,op=op,ns=t,count=count,
                                         checksum=check,processPeakRssKiB=int((WORK/"sample.rss").read_text())))
                    if expected is None:expected=checks
                    if expected!=checks:raise RuntimeError((name,expected,checks))
            results[kind+"."+str(n)]=dict(sha256={k:sha(v) for k,v in bins.items()},rows=rows)
    (PUB/"managed-vector.json").write_text(json.dumps(results,indent=2)+"\n")


if __name__=="__main__":
    extend()
