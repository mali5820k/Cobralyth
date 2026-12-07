# SPDX-FileCopyrightText: 2022 Muhammad H. Ali (mali5820k)
# SPDX-License-Identifier: MIT
"""Measure a source concordance and count allocations in the recorded Vector and managed cases."""
import hashlib
import json
import random
import re
import subprocess
import time

from build import HERE, ROOT, WORK, sha
from compare_sdks import AREA, LANES, sdk, save
from diagnostics import CC, OUT, VENDOR, diag_exe
from h2 import instrument, H2, IDS
from measure import toolchain
from validate import FLAGS, RENAMES, run, instrument as allocation_binary


def source_index(families=False):
    dirs = [ROOT/"compiler/selfhost",ROOT/"packages/native/h2o"]
    files = [d/n for d in dirs for n in (d/"sources.txt").read_text().splitlines()]
    data=b"\n".join(f.read_bytes() for f in files)
    (WORK/"source-index.input").write_bytes(data)
    words=re.findall(rb"[a-zA-Z_][a-zA-Z_0-9]*",data)
    names,counts={},{}
    for w in words:
        k=re.sub(rb"[0-9]",b"#",w.lower()) if families else w.lower()
        names.setdefault(k,w)
        counts[k]=counts.get(k,0)+1
    expected=b"".join(v+b" "+str(counts[k]).encode()+b"\n" for k,v in names.items())
    source=HERE/"tests/source-index.clyth"
    label="families" if families else "index"
    if families:
        original=source.read_text()
        statement="    string folded=spelling.lowercase();"
        if original.count(statement)!=1:
            raise ValueError("source concordance key construction changed")
        source=AREA/"source-families.clyth"
        source.write_text(original.replace(statement,(HERE/"tests/identifier-family-key.clyth.in").read_text().rstrip()))
    lanes={}
    for lane in LANES:
        prefix=sdk(lane)
        exe=AREA/(label+"-"+lane)
        ir=exe.with_suffix(".ll")
        run(prefix/"bin/clythc","build",source,"-o",exe,"--emit-llvm",ir)
        trace=exe.with_suffix(".trace.ll")
        trace.write_text(instrument(ir.read_text()))
        obj=exe.with_suffix(".o");run(CC,*FLAGS,"-c",trace,"-o",obj)
        objects=[]
        for i,p in enumerate([obj,prefix/"lib/standard.o",prefix/"lib/platform.o"]):
            to=AREA/f"index-diag-{i}.o";run("objcopy",*RENAMES,p,to);objects.append(to)
        traced=AREA/"index-audit"
        run(CC,*FLAGS,"-Wl,--gc-sections",*objects,H2/"counts.c",HERE/"controls/allocation-audit.c","-o",traced)
        diag=run(traced)
        if diag.stdout!=expected: raise RuntimeError(f"incorrect diagnostic concordance: {lane}")
        log=diag.stderr.decode()
        a=re.search(r"PROVIDER_ALLOC attempts=(\d+) peak=(\d+) live=0 bytes=0",log)
        if not a: raise RuntimeError(log)
        lanes[lane]=dict(executable=sha(exe),llvm=sha(ir),allocations=int(a[1]),peakLiveBytes=int(a[2]),
                         counts={IDS[int(i)]:int(v) for i,v in re.findall(r"PROVIDER_CALL (\d+) (\d+)",log)})
    rows=[]
    rng=random.Random(1729)
    for block in range(22):
        order=list(lanes);rng.shuffle(order)
        for lane in order:
            start=time.monotonic_ns()
            r=run("taskset","-c","2",AREA/(label+"-"+lane))
            elapsed=time.monotonic_ns()-start
            if r.stdout!=expected: raise RuntimeError(f"incorrect timed concordance: {lane}")
            rows.append(dict(block=block,lane=lane,warmup=block==0,ns=elapsed))
    save("sdk-families.json" if families else "sdk-concordance.json",dict(source=sha(source),corpus=hashlib.sha256(data).hexdigest(),
         files={str(f.relative_to(ROOT)):sha(f) for f in files},inputBytes=len(data),tokens=len(words),
         distinct=len(names),output=hashlib.sha256(expected).hexdigest(),lanes=lanes,rows=rows,cpu=2))


def phase_allocations():
    OUT.mkdir(exist_ok=True)
    result={}
    controls=HERE/"controls"
    includes=["-I"+str(VENDOR/p) for p in ("cc","rapidhash","experimental/stc/include","experimental/mlib")]
    for kind,providers in (("vector",("cc","stc","mlib")),("managed",("cc","stc","mlib-dict","mlib-oa"))):
        for provider in providers:
            for language in ("native","clyth"):
                lane=language+"-"+provider
                obj=AREA/f"alloc-{kind}-{lane}.o"
                if language=="native":
                    source=controls/(kind+".c")
                    flag="-DUSE_"+{"cc":"CC","stc":"STC","mlib":"MLIB","mlib-dict":"DICT","mlib-oa":"OA"}[provider]
                    if kind=="managed" and provider=="cc":
                        source=ROOT/"benchmarks/c/matched/record-large.c";flag="-DINLINE_KEYS=1"
                    run(CC,*FLAGS,"-DNDEBUG",*includes,flag,"-c",source,"-o",obj)
                    objects=[obj]
                else:
                    prefix=sdk("cc-"+provider+"-vec" if kind=="vector" and provider!="cc" else provider)
                    source=(HERE/"tests/vector-workload.clyth" if kind=="vector" else ROOT/"benchmarks/clyth/matched/record-large.clyth")
                    ir=obj.with_suffix(".ll")
                    run(prefix/"bin/clythc","emit-llvm",source,"-o",ir);run(CC,*FLAGS,"-c",ir,"-o",obj)
                    objects=[obj,prefix/"lib/standard.o",prefix/"lib/platform.o"]
                exe=diag_exe(kind,lane,objects,False)
                for size in ((1024,262144) if kind=="vector" else (262144,)):
                    (WORK/"size.bin").write_bytes(bytes([size!=1024]))
                    r=run(exe); lines=r.stdout.decode().splitlines()
                    counts=[list(map(int,t.split()[2:])) for t in r.stderr.decode().splitlines() if t.startswith("ALLOC ")]
                    if len(counts)!=len(lines):raise RuntimeError((lane,lines,counts))
                    for line,values in zip(lines,counts):
                        parts=line.split();op=parts[0] if kind=="managed" else "append"
                        measured=json.loads((ROOT/"benchmarks/results/experimental-providers/managed-vector.json").read_text())
                        verified=next(x for x in measured[f"{kind}.{size}"]["rows"] if x["lane"]==lane and x["op"]==op)
                        if tuple(map(int,parts[-2:]))!=(verified["count"],verified["checksum"]):raise RuntimeError(line)
                        result[f"{kind}.{size}.{op}.{lane}"]=dict(zip(("malloc","calloc","realloc","free","bytes"),values))
    save("sdk-phase-allocations.json",result)


def compiler_allocations():
    """Count the Clyth frontend only. System Zig/linker allocations are outside the audit."""
    records=json.loads((ROOT/"benchmarks/results/experimental-providers/sdk-selfbuild.json").read_text())["records"]
    result={}
    for name in LANES:
        prefix=sdk(name)
        source=prefix/"inputs/compiler" if "cstr" in name else ROOT/"compiler/selfhost"
        ir=AREA/"compiler-audit.ll"
        run(prefix/"bin/clythc","emit-llvm",source,"-o",ir)
        digest=next(r["llvm"] for r in records if r["lane"]==name)
        if sha(ir)!=digest: raise RuntimeError(f"unexpected compiler LLVM for {name}")
        exe=allocation_binary(prefix,ir)
        data=b"".join((source/n).read_bytes()+b"\n" for n in (source/"sources.txt").read_text().splitlines())+b"\n"
        frame=b"\0A1\napplication "+str(len(data)).encode()+b"\n"+data
        proc=subprocess.run([exe],input=frame,cwd=WORK,env=toolchain(),capture_output=True,timeout=90)
        match=re.search(rb"PROVIDER_ALLOC attempts=(\d+) peak=(\d+) live=(\d+) bytes=(\d+)",proc.stderr)
        if not match or hashlib.sha256(proc.stdout).hexdigest()!=digest:
            raise RuntimeError((name,proc.returncode,proc.stderr[-256:]))
        result[name]=dict(zip(("attempts","peakLiveBytes","live","bytes"),map(int,match.groups())))
        result[name].update(exit=proc.returncode,llvm=digest)
    save("sdk-compiler-allocations.json",result)


def confirm_families():
    first=json.loads((ROOT/"benchmarks/results/experimental-providers/sdk-families.json").read_text())
    if sha(WORK/"source-index.input")!=first["corpus"]:
        raise RuntimeError("confirmation corpus changed")
    rng=random.Random(94753)
    samples=[]
    for block in range(16):
        order=list(first["lanes"]);rng.shuffle(order)
        for lane in order:
            exe=AREA/("families-"+lane)
            if block==0 and sha(exe)!=first["lanes"][lane]["executable"]:
                raise RuntimeError(f"confirmation executable changed: {lane}")
            start=time.monotonic_ns()
            result=run("taskset","-c","2",exe)
            ns=time.monotonic_ns()-start
            if hashlib.sha256(result.stdout).hexdigest()!=first["output"]:
                raise RuntimeError(f"confirmation output changed: {lane}")
            samples.append(dict(lane=lane,block=block,warmup=block==0,ns=ns))
    save("sdk-families-confirmation.json",dict(seed=94753,cpu=2,corpus=first["corpus"],
                                              primary=sha(ROOT/"benchmarks/results/experimental-providers/sdk-families.json"),rows=samples))


if __name__=="__main__":
    import sys
    if sys.argv[1]=="allocations":
        phase_allocations()
    elif sys.argv[1]=="index":
        source_index()
    elif sys.argv[1]=="families":
        source_index(True)
    elif sys.argv[1]=="compiler":
        compiler_allocations()
    elif sys.argv[1]=="confirm":
        confirm_families()
    else: raise SystemExit("expected allocations, compiler, families, confirm or index")
