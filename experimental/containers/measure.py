# SPDX-FileCopyrightText: 2022 Muhammad H. Ali (mali5820k)
# SPDX-License-Identifier: MIT
"""Build private providers and interleave pinned native/Clyth trials on one allowed CPU."""
import argparse
import hashlib
import json
import os
import platform
import random
import re
import statistics
import subprocess
from pathlib import Path
from build import ROOT, HERE, WORK, QUALIFIED, PROVIDERS, build, sha
from notices import bundle


def invoke(command, **kwargs):
    return subprocess.run(command, cwd=WORK, check=True, **kwargs)


def toolchain():
    arch = platform.machine()
    return dict(os.environ, TMPDIR=str(WORK/"tmp"), ZIG_LOCAL_CACHE_DIR=str(WORK/".build/clythc/zig-local"),
                ZIG_GLOBAL_CACHE_DIR=str(WORK/".build/clythc/zig-global"),
                CLYTH_ZIG=str(QUALIFIED/f"zig/{arch}-linux/zig-{arch}-linux-0.16.0/zig"),
                CLYTH_ZIG_TARGET=f"{arch}-linux-musl", CLYTH_ZIG_STATIC="1", CLYTH_PRODUCTION_LTO="off")


def corpus():
    # Fixed workload: actual compiler/H2 source tokens, plus explicit boundary and binary cases.
    rng = random.Random(1729)
    records = []
    for source in ("compiler/selfhost/parser.clyth","benchmarks/clyth/h2o/plaintext.clyth"):
        tokens = re.findall(rb'[A-Za-z_][A-Za-z_0-9]*', (ROOT/source).read_bytes())
        records.extend(rng.choices(tokens, k=32))
    records.extend(bytes((i*17+n)%256 for i in range(n)) for n in list(range(24))+[31,63,127,255])
    records += [b"content-type", b"application/octet-stream", b"A\x00xyz"*12, b"\x00x", "café".encode()]
    return records


def build_kernels():
    (WORK/"tmp").mkdir(exist_ok=True,parents=True)
    (WORK/"native").mkdir(exist_ok=True)
    controls = HERE/"controls"
    vendor = ROOT/"third-party"
    sdk = {p: build(p, False) for p in PROVIDERS if p!="cc"}
    sdk["cc"] = QUALIFIED/"bin/clythc"
    sso = build("cc", True)
    tables, strings = {}, {}
    for p,cli in sdk.items():
        out=WORK/("table-clyth-"+p)
        invoke([cli, "build", HERE/"tests/table-workload.clyth", "-o", out, "--emit-llvm", out.with_suffix(".ll")])
        tables["clyth-"+p]=out
    cc = QUALIFIED/"libexec/zig-c.sh"
    options = [cc, "-O2", "-g0", "-s", "-DNDEBUG", "-ffunction-sections","-fdata-sections","-Wl,--gc-sections",
               "-I"+str(vendor/"cc"),"-I"+str(vendor/"rapidhash"),"-I"+str(vendor/"experimental/mlib"),
               "-I"+str(vendor/"experimental/stc/include")]
    for name,macro in zip(PROVIDERS,["CC","STC","DICT","OA"]):
        out=WORK/("table-native-"+name)
        invoke([*options,"-DUSE_"+macro,controls/"table.c","-o",out],env=toolchain())
        tables["native-"+name]=out
        ids={"rapidhash", "mlib" if name.startswith("mlib") else name}
        Path(str(out)+".licenses.json").write_text(json.dumps(bundle(ids),indent=2)+"\n")
    template=(HERE/"tests/string-workload.clyth.in").read_text()
    for lane,body in json.loads((HERE/"tests/string-lanes.json").read_text()).items():
        source=template
        for key,value in body.items(): source=source.replace(key,value)
        file=WORK/(lane+".clyth");file.write_text(source)
        exe=WORK/("string-"+lane)
        invoke([sso if lane=="clyth-stc" else sdk["cc"],"build",file,"-o",exe,"--emit-llvm",exe.with_suffix(".ll")])
        strings[lane]=exe
    # Same unmodified public string program compiled with the private frontend.
    out=WORK/"string-public-inline"
    invoke([sso,"build",WORK/"clyth-production.clyth","-o",out,"--emit-llvm",out.with_suffix(".ll")])
    strings["clyth-public-inline"]=out
    stc=vendor/"experimental/stc/src"
    out=WORK/"string-native-stc"
    invoke([*options,controls/"string.c",stc/"cstr_core.c",stc/"cstr_misc.c","-o",out],env=toolchain())
    strings["native-stc"]=out
    Path(str(out)+".licenses.json").write_text(json.dumps(bundle({"stc","utf8-dfa"}),indent=2)+"\n")
    return strings,tables


def measure(samples,cpu):
    strings,tables=build_kernels()
    rng=random.Random(20261128)
    rows=[]; records=corpus()
    packed=b"".join(bytes([len(r)])+r for r in records)
    operations=["map.insert","map.replace","map.hit","map.miss","map.erase","set.insert","set.hit","set.erase"]
    cases=[("strings."+name,"corpus.bin",bytes([i])+packed,strings)
           for i,name in enumerate(("copy","concat","find","slice"),1)]
    cases += [(f"{name}.{n}","table.bin",bytes([op,idx]),tables)
              for op,name in enumerate(operations,1) for idx,n in enumerate((1024,65536))]
    for case,path,data,lanes in cases:
        (WORK/path).write_bytes(data); expected=None
        for trial in range(samples+1):
            order=list(lanes); rng.shuffle(order)
            for position,lane in enumerate(order):
                run=invoke(["taskset","-c",str(cpu),lanes[lane]],capture_output=True,text=True,timeout=90)
                nanoseconds,count,check=map(int,run.stdout.split())
                if count<=0 or nanoseconds<=0: raise RuntimeError((case,lane,run.stdout))
                if expected is None: expected=(count,check)
                if expected!=(count,check): raise RuntimeError(("checksum mismatch",case,lane,expected,count,check))
                rows.append(dict(case=case,lane=lane,sample=trial,warmup=trial==0,position=position,
                                 operations=count,ns=nanoseconds,checksum=check))
    medians={}
    for case,_,_,lanes in cases:
        medians[case]={}
        for lane in lanes:
            timings=[r["ns"]/r["operations"] for r in rows if r["case"]==case and r["lane"]==lane and not r["warmup"]]
            medians[case][lane]=statistics.median(timings)
    result=dict(schema=1,qualified=False,cpu=cpu,host=platform.uname()._asdict(),
                cpuModel=next(l.split(':',1)[1].strip() for l in Path("/proc/cpuinfo").read_text().splitlines() if l.startswith("model name")),
                zig=invoke([toolchain()["CLYTH_ZIG"],"version"],capture_output=True,text=True).stdout.strip(),
                flags=["-O2","-g0","musl"],nativeDefines=["NDEBUG"],bootstrap=sha(QUALIFIED/"libexec/frontend"),
                sdk={p:json.loads((WORK/p/"receipt.json").read_text()) for p in (*PROVIDERS[1:],"cc-cstr")},
                source={str(p.relative_to(ROOT)):sha(p) for p in sorted(HERE.rglob("*"))
                        if p.is_file() and "__pycache__" not in p.parts},
                binaries={p.name:sha(p) for p in (*tables.values(),*strings.values())},
                corpusSha256=hashlib.sha256(packed).hexdigest(),corpusLengths=[len(r) for r in records],
                methodology="Single CPU, one warmup per lane per case, randomized interleaved complete blocks, per-kernel wall ns/op, no filtering. Memory diagnostics separate.",
                medianNsPerOp=medians,samples=rows)
    record=json.dumps(result,indent=2)+"\n"
    dest=ROOT/"benchmarks/results/experimental-providers";dest.mkdir(exist_ok=True)
    runid=hashlib.sha256(record.encode()).hexdigest()[:16];output=dest/(runid+".json");output.write_text(record);print(output)


if __name__=="__main__":
    args=argparse.ArgumentParser(description=__doc__);args.add_argument("--samples",type=int,default=9)
    args.add_argument("--cpu",type=int,default=min(os.sched_getaffinity(0)))
    opts=args.parse_args()
    if opts.samples<3: args.error("at least three measured repetitions")
    measure(opts.samples,opts.cpu)
