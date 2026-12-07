# SPDX-FileCopyrightText: 2022 Muhammad H. Ali (mali5820k)
# SPDX-License-Identifier: MIT
"""Build H2O as a real separate module, attribute provider operations, then time exposed variants."""
import argparse
import json
import os
import re
import statistics
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace
from build import ROOT,WORK,QUALIFIED,sha
from measure import toolchain
from validate import RENAMES,FLAGS

sys.path.insert(0,str(ROOT/"benchmarks/harness/h2"))
import benchmark_h2o as wire

H2=WORK/"h2"
MODULE=ROOT/"packages/native/h2o"
MAIN=ROOT/"benchmarks/clyth/h2o/plaintext.clyth"
CC=QUALIFIED/"libexec/zig-c.sh"
IDS=["buckets.get","buckets.place","buckets.remove","buckets.contains","buckets.add","stc.construct","inline.copy","external.copy","vector.capacity"]
NAMES=("cc","stc","mlib-dict","mlib-oa","cc-cstr")


def run(cmd,**kw):
    return subprocess.run(cmd,cwd=WORK,env=toolchain(),check=True,**kw)


def instrument(ir):
    fn=None;result=[]
    for line in ir.splitlines(keepends=True):
        m=re.match(r"define .*?@([^(]+)\(",line)
        if m: fn=m[1]
        result.append(line); label=line.strip()
        code=None
        if fn and label=="body:" and fn.startswith(("k.status.","k.result.")):
            for opname in IDS[:5]:
                family,method=opname.split(".")
                if ".intrinsic_Buckets.G." in fn and fn.endswith("."+method):code=opname
        if fn=="construct.StcString" and label=="entry:":code="stc.construct"
        if fn=="k.result.coreCapacity" and label=="body:":code="vector.capacity"
        if fn=="text.local.copy" and label in ("local:","external:"):code="inline.copy" if label=="local:" else "external.copy"
        if code: result.append(f"  call void @provider_count(i32 {IDS.index(code)})\n")
        if label=="}":fn=None
    return "".join(result)+"\ndeclare void @provider_count(i32)\n"


def compile_servers(names=NAMES):
    H2.mkdir(parents=True,exist_ok=True)
    (H2/"counts.c").write_text(f'#include <stdio.h>\nstatic unsigned long counts[{len(IDS)}];\n'
       'void provider_count(int n){++counts[n];}\n__attribute__((destructor)) static void show(void){'
       f'for(int i=0;i<{len(IDS)};i++)fprintf(stderr,"PROVIDER_CALL %d %lu\\n",i,counts[i]);}}\n')
    source=b"".join((MODULE/i).read_bytes()+b"\n" for i in (MODULE/"sources.txt").read_text().splitlines())+b"\n"
    for name in names:
        dest=H2/name;dest.mkdir(exist_ok=True)
        sdk=QUALIFIED if name=="cc" else WORK/name
        cli=sdk/"bin/clythc";mod=dest/"h2wire.cmod";ir=dest/"app.ll"
        run([cli,"build-module",MODULE,"--name","h2wire","-o",mod])
        run([cli,"build",MAIN,"--module","h2wire="+str(mod),"-o",dest/"server","--emit-llvm",ir])
        if sdk!=QUALIFIED:
            for product in (mod,dest/"server"):
                if Path(str(product)+".licenses.json").read_bytes()!=(sdk/"ExternalLicenses.json").read_bytes():
                    raise RuntimeError(f"incorrect notices on {product}")
        # Use the same public module frame and verify its compiled native object
        # identity before adding counters to either compilation unit.
        frame=b"\0L1\nh2wire "+str(len(source)).encode()+b"\n"+source
        m=run([sdk/"libexec/frontend"],input=frame,stdout=subprocess.PIPE).stdout
        mir=dest/"module.ll";mir.write_bytes(m)
        raw=dest/"module.o"
        run([CC,"-g0","-ffunction-sections","-fdata-sections","-Wno-override-module","-c",mir,"-o",raw])
        if raw.read_bytes()!=run(["ar","p",mod,"unit.o"],stdout=subprocess.PIPE).stdout:
            raise RuntimeError("diagnostic module is not the actual build input")
        objs=[]
        for key,src in (("main",ir),("module",mir)):
            traced=dest/(key+".trace.ll");traced.write_text(instrument(src.read_text()))
            obj=dest/(key+".trace.o");run([CC,*FLAGS,"-c",traced,"-o",obj]);objs.append(obj)
            traced.unlink()
        objs += [sdk/"lib/platform.o",sdk/"lib/standard.o"]
        auditobjs=[]
        for i,p in enumerate(objs):
            obj=dest/(str(i)+".audit.o");run(["objcopy",*RENAMES,p,obj]);auditobjs.append(obj)
        run([CC,*FLAGS,"-Wl,--gc-sections",*auditobjs,H2/"counts.c",
             ROOT/"experimental/containers/controls/allocation-audit.c","-o",dest/"traced"])
        mir.unlink();ir.unlink()


def exercise(pairs, providers=NAMES, receipt="h2.json", distinct_binaries=False):
    work=H2/"trials";work.mkdir(exist_ok=True)
    opt=SimpleNamespace(server_cpu=2,client_cpu=6,requests=65536,warmup=4096,
                        hardware_counters=False,legacy_runtime_audit=False)
    os.sched_setaffinity(0,{opt.client_cpu})
    rows={}; exposed=[]
    for name in providers:
        dest=H2/name;binary=dest/"server";trace=dest/"traced"
        ok=wire.check("Clyth H2O",binary,opt,work,"check-"+name)
        diag={}
        for n in (256,4096):
            opt.requests=n;opt.warmup=16
            wire.measure("Clyth H2O",trace,opt,work,"trace-"+name+"-"+str(n))
            log=(work/f"clyth-trace-{name}-{n}.log").read_text()
            counts={IDS[int(i)]:int(v) for i,v in re.findall(r"PROVIDER_CALL (\d+) (\d+)",log)}
            a=re.search(r"PROVIDER_ALLOC attempts=(\d+) peak=(\d+) live=0 bytes=0",log)
            if len(counts)!=len(IDS) or not a:raise RuntimeError(log)
            diag[n]=dict(counts=counts,allocations=int(a[1]),peakLiveBytes=int(a[2]))
        key="vector.capacity" if name.endswith("-vec") else ("inline.copy" if name=="cc-cstr" else "buckets.get")
        if diag[4096]["counts"][key]>diag[256]["counts"][key]:exposed.append(name)
        rows[name]=dict(binary=sha(binary),wire=ok["status"],counts=diag,timings=[])
    opt.requests=65536;opt.warmup=4096
    names=list(dict.fromkeys(["cc",*exposed]))
    if distinct_binaries:
        names=[]
        seen={}
        for name in providers:
            binary=rows[name]["binary"]
            rows[name]["timingLane"]=seen.setdefault(binary,name)
            if rows[name]["timingLane"]==name: names.append(name)
    names+=["native-c"]
    import random
    rng=random.Random(1729)
    cbin=ROOT/".build/bench-platform/h2/c-inline"
    rows["native-c"]=dict(binary=sha(cbin),wire=wire.check("C H2O inline",cbin,opt,work,"check-native")["status"],timings=[])
    for i in range(pairs):
        rng.shuffle(names)
        for name in names:
            path=ROOT/".build/bench-platform/h2/c-inline" if name=="native-c" else H2/name/"server"
            lane="C H2O inline" if name=="native-c" else "Clyth H2O"
            row=wire.measure(lane,path,opt,work,f"{name}-{i}")
            rows.setdefault(name,dict(binary=sha(path),timings=[]))["timings"].append(row)
    dest=ROOT/"benchmarks/results/experimental-providers"/receipt
    dest.write_text(json.dumps(dict(settings=vars(opt),exposed=exposed,results=rows),indent=2)+"\n")
    print(dest)


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("action",choices=["build","run"]);p.add_argument("--pairs",type=int,default=9)
    o=p.parse_args();compile_servers() if o.action=="build" else exercise(o.pairs)
