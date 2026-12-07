# SPDX-FileCopyrightText: 2022 Muhammad H. Ali (mali5820k)
# SPDX-License-Identifier: MIT
"""Measure actual self-rebuilds and identical application binaries for the private SDKs."""
import argparse
import hashlib
import json
import os
import random
import shutil
import subprocess
import time
from pathlib import Path

import h2
from build import ROOT, WORK, QUALIFIED, sha
from measure import toolchain

PUB = ROOT / "benchmarks/results/experimental-providers"
AREA = WORK / "comparison"
LANES = ("cc", "stc", "mlib-dict", "mlib-oa", "cc-cstr", "cc-stc-vec", "cc-mlib-vec",
         "mlib-dict-cstr", "mlib-oa-cstr")


def sdk(name):
    return QUALIFIED if name == "cc" else WORK / name


def save(name, data):
    text = json.dumps(data, indent=2) + "\n"
    (PUB / name).write_text(text)


def setup_stage(name):
    """Isolate the generation being executed, including the production control."""
    prefix = AREA / name
    base = sdk(name)
    for folder in ("bin", "libexec"):
        (prefix / folder).mkdir(parents=True, exist_ok=True)
    for folder in ("lib", "zig"):
        link = prefix / folder
        if not link.exists():
            link.symlink_to(base / folder)
    for src in (base / "bin").iterdir():
        shutil.copy2(src, prefix / "bin" / src.name)
    for src in (base / "libexec").iterdir():
        dest = prefix / "libexec" / src.name
        if src.name == "frontend":
            shutil.copy2(src, dest)
        elif not dest.exists():
            dest.symlink_to(src.resolve())
    if name != "cc":
        shutil.copy2(base / "ExternalLicenses.json", prefix)
    return prefix


def selfbuild():
    bases = {name:setup_stage(name) for name in LANES}
    rng = random.Random(1729)
    records, pins = [], {}
    historical = json.loads((PUB / "validation.json").read_text())["generations"]
    for block in range(4):
        order = list(LANES)
        rng.shuffle(order)
        for name in order:
            prefix = bases[name]
            launcher = prefix / "bin/clythc"
            frontend = prefix / "libexec/frontend"
            shutil.copy2(sdk(name) / "libexec/frontend", frontend)
            source = sdk(name) / "inputs/compiler" if "cstr" in name else ROOT / "compiler/selfhost"
            inputs = [(source / f).read_bytes() for f in (source / "sources.txt").read_text().splitlines()]
            source_digest = hashlib.sha256(b"\n".join(inputs)).hexdigest()
            for stage in (2, 3):
                out, ir = AREA / "rebuilt", AREA / "rebuilt.ll"
                command = ["taskset","-c","2",str(launcher),"build",str(source),"-o",str(out),"--emit-llvm",str(ir)]
                origin = sha(frontend)
                start = time.monotonic_ns()
                subprocess.run(command,cwd=WORK,env=toolchain(),check=True,capture_output=True,timeout=90)
                ns = time.monotonic_ns()-start
                pair = dict(llvm=sha(ir),executable=sha(out))
                if pins.setdefault(name,pair)!=pair:
                    raise RuntimeError(f"generation divergence in {name}")
                if name in historical and pair != dict(llvm=historical[name][0]["llvm"],executable=historical[name][0]["binary"]):
                    raise RuntimeError(f"{name} differs from validated checkpoint")
                records.append(dict(block=block,warmup=block==0,lane=name,stage=stage,ns=ns,launcher=origin,
                                    source=source_digest,command=command,**pair))
                shutil.copy2(out,frontend)
            print(block,name,round(ns/1e9,3),flush=True)
    save("sdk-selfbuild.json",dict(cache="one warmup block; shared warm local Zig caches",cpu=2,
                                  scheduleSeed=1729,records=records))


if __name__ == "__main__":
    import sys
    AREA.mkdir(parents=True,exist_ok=True)
    if sys.argv[1]=="selfbuild":
        selfbuild()
    elif sys.argv[1]=="servers":
        h2.compile_servers(LANES)
    elif sys.argv[1]=="wire":
        h2.exercise(15,LANES,"sdk-h2.json",True)
    else:
        raise SystemExit("expected selfbuild, servers or wire")
