# SPDX-FileCopyrightText: 2022 Muhammad H. Ali (mali5820k)
# SPDX-License-Identifier: MIT
"""Check native results, negative ownership admission, allocation ordinals and generation identity."""
import json
import os
import re
import subprocess
from pathlib import Path
from build import HERE,ROOT,WORK,QUALIFIED,sha
from measure import toolchain

OUT = WORK/"validation"
CC = QUALIFIED/"libexec/zig-c.sh"
FLAGS = ["-O2","-g0","-Wno-override-module","-ffunction-sections","-fdata-sections"]
RENAMES = [arg for n in ("malloc","calloc","realloc","free") for arg in ("--redefine-sym",n+"=provider_"+n)]


def run(*args, **kwargs):
    return subprocess.run(args, cwd=WORK, env=toolchain(),check=True,capture_output=True,**kwargs)


def compile_case(sdk,source,label):
    exe=OUT/label;ir=exe.with_suffix(".ll")
    run(sdk/"bin/clythc","build",source,"-o",exe,"--emit-llvm",ir)
    if Path(str(exe)+".licenses.json").read_bytes()!=(sdk/"ExternalLicenses.json").read_bytes():
        raise RuntimeError(f"wrong notice bundle for {label}")
    run(exe)
    return ir


def instrument(sdk,ir):
    name = ir.stem
    obj=OUT/(name+".o")
    run(CC,*FLAGS,"-c",ir,"-o",obj)
    objs=[]
    for i,path in enumerate((obj,sdk/"lib/platform.o",sdk/"lib/standard.o")):
        renamed=OUT/f"{name}.audit-{i}.o"
        run("objcopy",*RENAMES,path,renamed);objs.append(renamed)
    binary=OUT/(name+".audit")
    run(CC,*FLAGS,"-Wl,--gc-sections",*objs,HERE/"controls/allocation-audit.c","-o",binary)
    return binary


def allocation_run(binary, fail=0):
    proc=subprocess.run([binary],cwd=WORK,env=dict(toolchain(),PROVIDER_FAIL_AT=str(fail)),capture_output=True,text=True)
    match=re.search(r"PROVIDER_ALLOC attempts=(\d+) peak=(\d+) live=(\d+) bytes=(\d+)",proc.stderr)
    if match is None or (match[3],match[4])!=("0","0") or proc.returncode != (1 if fail else 0):
        raise RuntimeError((str(binary),fail,proc.returncode,proc.stderr))
    return dict(failAt=fail,exit=proc.returncode,attempts=int(match[1]),peakBytes=int(match[2]),live=0,bytes=0)


def converge(sdk):
    compiler=sdk/"inputs/compiler" if (sdk/"inputs/compiler").exists() else ROOT/"compiler/selfhost"
    driver=sdk/"bin/clythc";frontend=sdk/"libexec/frontend"
    import shutil
    backup=OUT/(sdk.name+"-bootstrap-frontend");shutil.copy2(frontend,backup)
    generations=[]
    try:
        for gen in (2,3):
            product=OUT/(sdk.name+"-generation"+str(gen));ir=product.with_suffix(".ll")
            run(driver,"build",compiler,"-o",product,"--emit-llvm",ir)
            generations.append(dict(generation=gen,launcher=sha(frontend),binary=sha(product),llvm=sha(ir)))
            shutil.copy2(product,frontend)
        if any(generations[0][k]!=generations[1][k] for k in ("binary","llvm")):
            raise RuntimeError(("self-rebuild divergence",generations))
    finally:
        shutil.copy2(backup,frontend)
    return generations


def validate():
    OUT.mkdir(exist_ok=True)
    report={"cases":{},"allocationSweeps":{},"generations":{}}
    for name in ("stc","mlib-dict","mlib-oa","cc-cstr"):
        sdk=WORK/name; p=sdk.name
        record={}
        if name=="cc-cstr":
            cases={k:ROOT/f"tests/conformance/{k}.clyth" for k in ("dynamic-string","string-methods","string-window","observed-string","append-independence","repeated-append","private-string-input","access-effects","byte-string","record-keys")}
            cases.update({"public-long-failure":HERE/"tests/public-long-failure.clyth","cstr-short":HERE/"tests/cstr-short.clyth","inline-alias":HERE/"tests/inline-alias.clyth","public-text":HERE/"tests/public-text.clyth","cstr":HERE/"tests/cstr.clyth","string-failure":HERE/"tests/string-failure.clyth"})
        else:
            cases={case:ROOT/f"tests/conformance/{case}.clyth" for case in (
                "associative","record-keys","record-map-resource","record-map","table-relocation","bucket-group-copy","bucket-copy-unwind")}
            cases["collisions"]=HERE/"tests/collisions.clyth"
            cases["table-failure"]=HERE/"tests/table-failure.clyth"
        for key,source in cases.items():
            ir=compile_case(sdk,source,p+"-"+key)
            record[key]={"source":sha(source),"llvm":sha(ir),"exit":0}
            if key.endswith("-failure") or key in ("cstr","cstr-short"):
                binary=instrument(sdk,ir); success=allocation_run(binary); rows=[success]
                if key.endswith("-failure"):
                    for i in range(1,success["attempts"]+1):
                        rows.append(allocation_run(binary,i))
                if key=="cstr-short" and success["attempts"]!=0:
                    raise RuntimeError(("inline short string unexpectedly allocated",success))
                report["allocationSweeps"][p+"-"+key]=rows
        if name=="cc-cstr":
            for case in ("cstr-expired","cstr-clear"):
                src=HERE/("tests/"+case+".clyth")
                r=subprocess.run([sdk/"bin/clythc","emit-llvm",src,"-o",OUT/"expired.ll"],cwd=WORK,capture_output=True,text=True)
                if r.returncode!=1 or "expired view" not in r.stderr: raise RuntimeError(r)
                record[case]={"exit":1,"diagnostic":r.stderr.strip()}
        report["cases"][p]=record
        report["generations"][p]=converge(sdk)
    source=HERE/"controls/cstr-check.c"
    vendor=ROOT/"third-party/experimental/stc"
    binary=OUT/"native-cstr"
    run(CC,*FLAGS,"-DNDEBUG","-Wl,--gc-sections","-I"+str(vendor/"include"),source,
        vendor/"src/cstr_core.c",vendor/"src/cstr_misc.c","-o",binary)
    report["nativeCstr"]=dict(source=sha(source),binary=sha(binary),stdout=run(binary).stdout.decode().strip(),exit=0)
    for name in ("cc-stc-vec","cc-mlib-vec"):
        if not (WORK/name/"receipt.json").is_file():
            from build import build
            build("cc",False,name.split("-")[1])
        report["cases"][name]={}
        for case in ("dense-append-growth","directory-copy","vector-splice","dynamic-order","detached-view","vector-methods"):
            src=ROOT/f"tests/conformance/{case}.clyth"
            ir=compile_case(WORK/name,src,name+"-"+case)
            report["cases"][name][case]=dict(source=sha(src),llvm=sha(ir),exit=0)
        report["generations"][name]=converge(WORK/name)
    path=ROOT/"benchmarks/results/experimental-providers/validation.json"
    path.write_text(json.dumps(report,indent=2)+"\n")
    print(path)


if __name__=="__main__":
    validate()
