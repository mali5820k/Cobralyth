#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 Muhammad H. Ali
# SPDX-License-Identifier: MIT
"""Exercise the installer's public compiler and local registry in an isolated checkout-free root."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess

HERE=Path(__file__).resolve().parent
CASES=[
    ("h2frame",["h2wire@0.1.0"],"h2frame.clyth"),
    ("web",["web@0.1.0"],"web@0.1.0/examples/service.clyth"),
    ("aes",["aesgcm@0.1.0"],"aes.clyth"),
    ("https-get",["tlsclient@0.3.0"],"tlsclient@0.3.0/examples/get.clyth"),
    ("https-serve",["tlsserver@0.1.0","web@0.1.0"],"tlsserver@0.1.0/examples/https.clyth"),
    ("gui",["gui@0.2.0"],"gui@0.2.0/examples/studio.clyth"),
    ("graphics",["graphics@0.1.0"],"@graphics"),
    ("canvas",["raycore@0.1.0"],"raycore@0.1.0/examples/specimen.clyth"),
    ("serial",["serial@0.1.2"],"serial@0.1.2/tests/client.clyth"),
]

def digest(path):return hashlib.sha256(path.read_bytes()).hexdigest()

def compile_cases(sdk,registry,work):
    work.mkdir(exist_ok=True,parents=True)
    cc=sdk/"bin/clythc";pm=sdk/"bin/clythp"
    report={}
    for name,roots,src in CASES:
        project=work/name;project.mkdir(exist_ok=True)
        lock=project/"clyth.lock";dest=project/".clythp"
        selected=registry
        if len(roots)==1:
            shutil.copyfile(registry/"locks"/(roots[0]+".lock"),lock)
        else:
            # A clythp lock names one canonical closure. Publish a local project
            # manifest for the combined example rather than concatenating locks.
            selected=project/"registry"
            selected.mkdir(exist_ok=True)
            # Reset the private index so repeating this fixture never republishes
            # an existing version. Keep the immutable object cache.
            shutil.copyfile(registry/"index",selected/"index")
            shutil.copytree(registry/"objects",selected/"objects",dirs_exist_ok=True)
            meta=project/"dependency-project";meta.mkdir(exist_ok=True)
            (meta/"package.json").write_text(json.dumps({"name":"sdkfixture","version":"0.1.0","license":"MIT","credits":["Muhammad H. Ali (mali5820k)"],"dependencies":roots})+"\n")
            shutil.copyfile(registry/"LICENSE",meta/"LICENSE")
            (meta/"sources.txt").write_text("deps.clyth\n")
            (meta/"deps.clyth").write_text("// SPDX-License-Identifier: MIT\nbool sdkFixtureReady(){return true;}\n")
            subprocess.run([pm,"--registry",selected,"publish",meta],check=True,capture_output=True)
            subprocess.run([pm,"--registry",selected,"lock","sdkfixture@0.1.0","-o",lock],check=True,capture_output=True)
        proc=subprocess.run([pm,"--offline","--registry",selected,"sync",lock,"--dest",dest],cwd=project,capture_output=True,text=True,timeout=25)
        if proc.returncode:raise RuntimeError(f"{name}: {proc.stderr}")
        source=src
        if not src.startswith("@"):
            original=dest/"current"/src if "/" in src else HERE/src
            shutil.copy2(original,project/"main.clyth");source="main.clyth"
        cmd=[cc,"build",source]
        if name!="web":cmd+=["--package-lock",lock,"--package-dir",dest]
        cmd+=["-o","application"]
        env=os.environ|{"TMPDIR":str(project/"tmp")}
        (project/"tmp").mkdir(exist_ok=True)
        built=subprocess.run(cmd,cwd=project,env=env,capture_output=True,text=True,timeout=120)
        (project/"build.log").write_text(built.stdout+built.stderr)
        if built.returncode:
            report[name]={"buildError":built.stdout+built.stderr}
        else:
            exe=project/"application";side=project/"application.licenses.json"
            dynamic=subprocess.check_output(["readelf","-d",exe],text=True)
            if "NEEDED" in dynamic:raise ValueError(f"unexpected dynamic dependency in {exe}")
            components=json.loads(side.read_bytes())["components"]
            report[name]={"executableSha256":digest(exe),"noticeSha256":digest(side),"elfNeeded":[],
                          "notices":sorted(c["id"] for c in components),"source":src,"roots":roots}
        (work/"build-results.json").write_text(json.dumps(report,sort_keys=True,indent=2)+"\n")
        print(name,"PASS" if built.returncode==0 else "FAILED",flush=True)
    return report

if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    for arg in ("sdk","registry","work"):parser.add_argument("--"+arg,type=Path,required=True)
    args=parser.parse_args()
    results=compile_cases(args.sdk.resolve(),args.registry.resolve(),args.work.resolve())
    raise SystemExit(1 if any("buildError" in v for v in results.values()) else 0)
