# SPDX-FileCopyrightText: 2022 Muhammad H. Ali (mali5820k)
# SPDX-License-Identifier: MIT
"""Count timed allocations and hardware events, verify union aliasing, and test actual applications."""
import argparse
import json
import os
import random
import re
import statistics
import subprocess
import time
from pathlib import Path
from build import ROOT, HERE, WORK, QUALIFIED, sha
from measure import corpus,toolchain
from validate import FLAGS,run

CC=QUALIFIED/"libexec/zig-c.sh"
OUT=WORK/"diagnostics"
PUB=ROOT/"benchmarks/results/experimental-providers"
CTRL=ROOT/"benchmarks/c/matched"
VENDOR=ROOT/"third-party"
def native_objects(lane,kind):
    incs=["-DNDEBUG"]+["-I"+str(VENDOR/p) for p in ("experimental/stc/include","experimental/mlib","cc","rapidhash")]
    sources=[HERE/"controls"/(kind+".c")]
    flags=[]
    if kind=="string":
        sources += [VENDOR/"experimental/stc/src"/n for n in ("cstr_core.c","cstr_misc.c")]
    else:
        flags=["-DUSE_"+{"cc":"CC","stc":"STC","mlib-dict":"DICT","mlib-oa":"OA"}[lane.removeprefix("native-")]]
    objects=[]
    for i,src in enumerate(sources):
        p=OUT/f"{kind}-{lane}-{i}.o";run(CC,*FLAGS,*incs,*flags,"-c",src,"-o",p);objects.append(p)
    return objects


def clyth_objects(lane,kind):
    if kind=="string":
        sdk=QUALIFIED if lane=="clyth-production" else WORK/"cc-cstr"
        name="public-inline" if lane=="clyth-public-inline" else lane
        ir=WORK/("string-"+name+".ll")
    else:
        provider=lane.removeprefix("clyth-");sdk=QUALIFIED if provider=="cc" else WORK/provider
        ir=WORK/("table-"+lane+".ll")
    obj=OUT/(ir.stem+".o");run(CC,*FLAGS,"-c",ir,"-o",obj)
    return [obj,sdk/"lib/standard.o",sdk/"lib/platform.o"]


def diag_exe(kind,lane,objects,pmu):
    syms=["clock_gettime"] if pmu else ["clock_gettime","malloc","calloc","realloc","free"]
    renames=[a for s in syms for a in ("--redefine-sym",s+"=observed_"+s)]
    inputs=[]
    for i,p in enumerate(objects):
        dst=OUT/f"{kind}-{lane}-{i}.renamed.o";run("objcopy",*renames,p,dst);inputs.append(dst)
    name="counters" if pmu else "allocations";out=OUT/f"{kind}-{lane}.{name}"
    run(CC,*FLAGS,"-Wl,--gc-sections",*inputs,CTRL/f"phase-{name}.c","-o",out)
    return out


def counters(pmu):
    OUT.mkdir(exist_ok=True)
    report={}
    for kind in ("string","table"):
        lanes=("clyth-production","clyth-public-inline","clyth-stc","native-stc") if kind=="string" else tuple(
            f"{lang}-{p}" for lang in ("clyth","native") for p in ("cc","stc","mlib-dict","mlib-oa"))
        for lane in lanes:
            objects=(clyth_objects if lane.startswith("clyth") else native_objects)(lane,kind)
            exe=diag_exe(kind,lane,objects,pmu)
            for op in range(1,5 if kind=="string" else 9):
                records=corpus()
                path=WORK/("corpus.bin" if kind=="string" else "table.bin")
                path.write_bytes(bytes([op]) + (b"".join(bytes([len(r)])+r for r in records) if kind=="string" else bytes([1])))
                proc=subprocess.run(["taskset","-c","2",exe],cwd=WORK,capture_output=True,text=True)
                if proc.returncode==77 and pmu:
                    report["unavailable"]=proc.stderr.strip()
                    (PUB/"pmu.json").write_text(json.dumps(report,indent=2)+"\n");print(proc.stderr.strip());return
                proc.check_returncode()
                prefix="PMU " if pmu else "ALLOC "
                rows=[list(map(int,l.split()[1:])) for l in proc.stderr.splitlines() if l.startswith(prefix)]
                assert len(rows)==(len(records) if kind=="string" else 1),(lane,len(rows))
                report[f"{kind}.{op}.{lane}"]=dict(columns="phase enabled running instructions cycles branches branch_misses cache_misses" if pmu else
                    "phase malloc calloc realloc free requested_bytes",rows=rows,operations=int(proc.stdout.split()[1]),checksum=int(proc.stdout.split()[2]))
    (PUB/("pmu.json" if pmu else "allocations.json")).write_text(json.dumps(report,indent=2)+"\n")


def codegen():
    sdk=WORK/"cc-cstr";OUT.mkdir(exist_ok=True)
    ir=OUT/"alias.ll"
    run(sdk/"bin/clythc","emit-llvm",HERE/"tests/inline-alias.clyth","-o",ir)
    raw=ir.read_text()
    start=raw.index("define internal i1 @k.status.StcString.setSize(");end=raw.index("\n}",start)+2
    setsize=raw[start:end]
    # Recreate precisely the invalid annotation for an isolated negative control.
    wrong,edits=re.subn(r"(store i8 %r\d+, ptr %r\d+)\n",r"\1, !tbaa !5\n",setsize)
    if edits!=2:raise RuntimeError("unexpected byte-store IR")
    bad=OUT/"bad-alias.ll";bad.write_text(raw[:start]+wrong+raw[end:])
    record={}
    for name,source in (("fixed",ir),("disjoint_annotation",bad)):
        opt=OUT/(name+".opt.ll");asm=OUT/(name+".s");exe=OUT/name
        run(CC,*FLAGS,"-S","-emit-llvm",source,"-o",opt);run(CC,*FLAGS,"-S",source,"-o",asm)
        run(CC,*FLAGS,"-Wl,--gc-sections",source,sdk/"lib/platform.o",sdk/"lib/standard.o","-o",exe)
        r=subprocess.run([exe],cwd=WORK)
        record[name]=dict(exit=r.returncode,llvm=sha(source),binary=sha(exe),
             optimizedMain=re.search(r"define [^\n]*@clyth_program\([^\n]*\{.*?\n}",opt.read_text(),re.S)[0][-1800:],
             assembly=asm.read_text().split("clyth_program:",1)[1].split(".Lfunc_end",1)[0][:1400])
    assert record["fixed"]["exit"]==0 and record["disjoint_annotation"]["exit"]!=0,record
    record["byteStores"]=setsize
    (PUB/"alias-codegen.json").write_text(json.dumps(record,indent=2)+"\n")


def applications():
    OUT.mkdir(exist_ok=True)
    public=QUALIFIED/"bin/clythc"; sdk=WORK/"cc-cstr"; cli=sdk/"bin/clythc"
    source=ROOT/"compiler/selfhost"; data=b"".join((source/i).read_bytes()+b"\n" for i in (source/"sources.txt").read_text().splitlines())+b"\n"
    frame=b"\0A1\napplication "+str(len(data)).encode()+b"\n"+data
    # Use the validated experimental self-rebuilt binary for measured frontend work.
    lanes={"production":QUALIFIED/"libexec/frontend","private":WORK/"validation/cc-cstr-generation3"}
    rows=[];ids={};rng=random.Random(1729)
    for trial in range(13):
        order=list(lanes);rng.shuffle(order)
        for name in order:
            exe=lanes[name];t=time.monotonic_ns();r=run("taskset","-c","2",exe,input=frame)
            elapsed=time.monotonic_ns()-t
            import hashlib
            digest=hashlib.sha256(r.stdout).hexdigest()
            if ids.setdefault(name,digest)!=digest:raise RuntimeError("unstable compiler output")
            rows.append(dict(trial=trial,lane=name,ns=elapsed,warmup=trial==0))
    report=dict(canonical=dict(frontendOnly=True,llvm=ids,binaries={k:sha(v) for k,v in lanes.items()},rows=rows),json={})
    for label, path, action in (
        ("string-module", "module-src/runtime/string/src/string.clyth", "build-module"),
        ("native-module", "module-src/runtime/yyjson_clyth/src/yyjson.clyth", "build-module"),
        ("native-parser", "ecosystem/tests/yyjson_bench.clyth", "build"),
        ("ffi-control", "benchmarks/clyth/json/yyjson_kernel.clyth", "build"),
    ):
        src=ROOT/path
        report["json"][label]={}
        for key,compiler in (("production",public),("private",cli)):
            args=[compiler,action,src,"-o",OUT/(label+"-"+key)]
            if action=="build-module":
                args.extend(["--name","string" if label=="string-module" else "yyjson_clyth"])
                if label=="native-module" and report["json"]["string-module"][key]["exit"]==0:
                    args.extend(["--module","string="+str(OUT/("string-module-"+key))])
            r=subprocess.run(args,cwd=WORK,env=toolchain(),capture_output=True,text=True)
            report["json"][label][key]=dict(path=path,source=sha(src),exit=r.returncode,diagnostic=r.stderr.strip())
    (PUB/"applications.json").write_text(json.dumps(report,indent=2)+"\n")


def build_cost():
    """Time the complete warm CLI invocation for identical public Map/Set source."""
    OUT.mkdir(exist_ok=True)
    source=HERE/"tests/table-workload.clyth"
    inputs={name:(QUALIFIED if name=="cc" else WORK/name)/"bin/clythc"
            for name in ("cc","stc","mlib-dict","mlib-oa")}
    result=dict(source=sha(source),cpu=2,cache="warm local Zig caches",samples=[])
    rng=random.Random(1729)
    for trial in range(8):
        order=list(inputs)
        rng.shuffle(order)
        for lane in order:
            exe=OUT/("table-build-"+lane)
            ref=WORK/("table-clyth-"+lane)
            start=time.monotonic_ns()
            run("taskset","-c","2",inputs[lane],"build",source,"-o",exe)
            elapsed=time.monotonic_ns()-start
            digest=sha(exe)
            if digest!=sha(ref): raise RuntimeError(f"{lane} differs from measured executable")
            result["samples"].append(dict(lane=lane,trial=trial,warmup=trial==0,ns=elapsed,
                                          bytes=exe.stat().st_size,sha256=digest))
    (PUB/"build-cost.json").write_text(json.dumps(result,indent=2)+"\n")


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("mode",choices=["allocations","pmu","codegen","applications","build-cost"])
    mode=p.parse_args().mode
    if mode=="applications":applications()
    elif mode=="build-cost":build_cost()
    elif mode=="codegen":codegen()
    else:counters(mode=="pmu")
