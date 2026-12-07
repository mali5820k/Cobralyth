# SPDX-FileCopyrightText: 2022 Muhammad H. Ali (mali5820k)
# SPDX-License-Identifier: MIT
"""Verify candidate public CLI, table counterexamples, exact cleanup, and two generations."""
import argparse
import hashlib
import json
import os
import re
import shutil
import subprocess
from pathlib import Path
from build import HERE,ROOT,WORK,SDK,private_notices

def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()

def qualify(label, receipt=None, *, sealed_grouped=False):
    sdk=WORK/(label+"-sdk");cli=sdk/"bin/clythc";prefix=WORK/("qualification-"+label)
    prefix.mkdir(exist_ok=True)
    path=receipt if receipt is not None else prefix/"qualification.json"
    if receipt is not None and path.exists():
        raise ValueError(f"qualification receipt already exists: {path}")
    env=dict(os.environ,TMPDIR=str(sdk/"tmp"),ZIG_GLOBAL_CACHE_DIR=str(ROOT/".build/clythc/zig-global"),ZIG_LOCAL_CACHE_DIR=str(ROOT/".build/clythc/zig-local"))
    def invoke(*args,env_overrides=None):
        return subprocess.run(args,env=env|(env_overrides or {}),cwd=ROOT,capture_output=True,text=True)
    def run(*args):
        p=invoke(*args)
        if p.returncode:raise RuntimeError((list(map(str,args)),p.returncode,p.stderr[-2000:]))
        return p
    def instrument(ir):
        names=("malloc","realloc","free","calloc")
        cc=SDK/"libexec/zig-c.sh";obj=prefix/(ir.stem+".o");audit=prefix/(ir.stem+".audit")
        run(cc,"-g0","-Wno-override-module","-c",ir,"-o",obj)
        targets=[]
        for src in (obj,sdk/"lib/platform.o",sdk/"lib/standard.o"):
            dest=prefix/(src.stem+".instrumented.o")
            args=[arg for name in names for arg in ("--redefine-sym",f"{name}=provider_{name}")]
            run("objcopy",*args,src,dest);targets.append(dest)
        run(cc,"-g0","-Wl,--gc-sections",*targets,ROOT/"experimental/containers/controls/allocation-audit.c",
            sdk/"lib/allocator.o","-o",audit)
        results=[];limit=0;i=0
        while i<=limit:
            proc=invoke(audit,env_overrides={"PROVIDER_FAIL_AT":str(i)})
            match=re.search(r"PROVIDER_ALLOC attempts=(\d+) peak=(\d+) live=(\d+) bytes=(\d+)",proc.stderr)
            if not match or tuple(map(int,match.groups()[2:]))!=(0,0) or proc.returncode!=(1 if i else 0):raise ValueError((audit,i,proc.returncode,proc.stderr))
            if i==0:limit=int(match[1])
            results.append(dict(ordinal=i,exit=proc.returncode,allocations=int(match[1]),peakRequestedBytes=int(match[2]),live=0,liveBytes=0));i+=1
        return results
    if not sealed_grouped:
        private_notices(sdk,SDK,label in ("group","high","addressed","positioned","prefetched","split","cluster","reverse","linear","compact","spread","balanced"))
    files={name:ROOT/f"tests/conformance/{name}.clyth" for name in ("associative","record-keys","record-map-resource","record-map","table-relocation","bucket-group-copy","bucket-copy-unwind","managed-map-publication")}
    files.update({name:ROOT/f"experimental/containers/tests/{name}.clyth" for name in ("collisions","table-failure")})
    files["churn"]=HERE/"churn.clyth"
    if sealed_grouped or label in ("split","cluster","reverse","linear","compact","spread","balanced"):
        files["layout-lifecycle"]=HERE/"layout-lifecycle.clyth"
        files["layout-hook"]=HERE/"layout-hook.clyth"
    expected={c["id"] for c in json.loads((sdk/"ExternalLicenses.json").read_bytes())["components"]}
    report=dict(lane=label,base=SDK.name,cases={},audit={},generations=[])
    for name,src in files.items():
        out=prefix/name;ir=prefix/(name+".ll")
        run(cli,"build",src,"-o",out,"--emit-llvm",ir);run(sdk/"libexec/audit_no_gnu_abi.sh",out);run(out)
        notice_ids={c["id"] for c in json.loads(Path(str(out)+".licenses.json").read_bytes())["components"]}
        assert notice_ids==expected
        report["cases"][name]=dict(source=sha(src),llvm=sha(ir),elf=sha(out),exit=0,abiPassed=True,notices=sorted(notice_ids))
        if name in ("managed-map-publication","table-failure","bucket-copy-unwind","layout-lifecycle","layout-hook") or ((sealed_grouped or label in ("split","cluster","reverse","linear","compact","spread","balanced")) and name=="bucket-group-copy"):
            report["audit"][name]=instrument(ir)
    compiler=sdk/"inputs/compiler";frontend=sdk/"libexec/frontend"
    backup=prefix/"stage1-frontend";shutil.copy2(frontend,backup)
    try:
        for gen in (2,3):
            exe=prefix/f"gen{gen}";ir=prefix/f"gen{gen}.ll"
            launcher=sha(frontend)
            run(cli,"build",compiler,"-o",exe,"--emit-llvm",ir);run(sdk/"libexec/audit_no_gnu_abi.sh",exe)
            report["generations"].append(dict(launcherFrontend=launcher,llvm=sha(ir),elf=sha(exe)))
            shutil.copy2(exe,frontend)
        assert all(report["generations"][0][k]==report["generations"][1][k] for k in ("llvm","elf"))
    finally:shutil.copy2(backup,frontend)
    path.write_text(json.dumps(report,indent=2)+"\n");print(path)

if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("label",choices=["scalar","group","high","integrated","addressed","positioned","prefetched","split","cluster","reverse","linear","compact","spread","balanced"])
    p.add_argument("--receipt",type=Path,help="publish a new receipt at this path")
    args=p.parse_args()
    qualify(args.label,args.receipt)
