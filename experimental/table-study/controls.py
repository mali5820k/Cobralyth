# SPDX-FileCopyrightText: 2022 Muhammad H. Ali (mali5820k)
# SPDX-License-Identifier: MIT
"""Prepare pinned inputs independently, then build focused native controls offline."""
import argparse
import hashlib
import os
import subprocess
import tarfile
import urllib.request
from pathlib import Path
from build import HERE,ROOT,WORK
from attribution import entries
import json

ANKERL="3234af2c03549bc85656bfd3a86993bf1cd8aef1"
EMILIB="e7c21567a8b28130c9ba290829f4220a50337877"
EMHASH_SHA="d6e1248da35e3c59932859482ac617b70a4f5c0068e4bcfe4da94282fdbb7c21"
SRC=WORK/"upstream"

def prepare():
    SRC.mkdir(parents=True,exist_ok=True)
    assets={
        "unordered_dense.h":(f"https://raw.githubusercontent.com/martinus/unordered_dense/{ANKERL}/include/ankerl/unordered_dense.h","bc1174255ec5052ec6b82d69fb8e58b4d29615306996241df33f2c4cc47465a1"),
        "stl.h":(f"https://raw.githubusercontent.com/martinus/unordered_dense/{ANKERL}/include/ankerl/stl.h","954c0d08b6e14cc328dd1fdd359333f91a26546e6062c8b03c0b04056296e786"),
        "emhash.tar.gz":(f"https://codeload.github.com/ktprime/emhash/tar.gz/{EMILIB}",EMHASH_SHA),
    }
    for name,(url,expected) in assets.items():
        path=SRC/name
        data=path.read_bytes() if path.is_file() else urllib.request.urlopen(url,timeout=45).read()
        if hashlib.sha256(data).hexdigest()!=expected:raise ValueError((url,"digest mismatch"))
        if not path.exists():path.write_bytes(data)
    with tarfile.open(SRC/"emhash.tar.gz") as arch:
        for name in ("include/emilib/config.h","include/emilib/emihmap2.hpp","include/emilib/emihset2.hpp","LICENSE","THIRDPARTY_LICENSES.md"):
            member=f"emhash-{EMILIB}/{name}"
            dest=SRC/member;dest.parent.mkdir(parents=True,exist_ok=True)
            dest.write_bytes(arch.extractfile(member).read())

def build(args):
    boost=args.boost_include
    if not (boost/"boost/unordered/detail/foa/core.hpp").is_file():raise SystemExit("Missing Boost 1.90 headers; set --boost-include.")
    if hashlib.sha256((boost/"boost/unordered/detail/foa/core.hpp").read_bytes()).hexdigest()!="b7cbe1da71b8879658945233faaca48935d45d07be5925f77aefe19d297b76da": raise ValueError("Boost.Unordered control source differs from pinned 1.90 header")
    crate=args.hashbrown
    if not crate:
        crate=next((ROOT/".build/http-portfolio/deps/cargo/registry/src").glob("*/hashbrown-0.17.2"),None)
    if not crate or json.loads((crate/".cargo_vcs_info.json").read_text())["git"]["sha1"]!="838464314d0fac9e797c9dc1da99e5a4c07c54ae":raise SystemExit("Missing pinned hashbrown 0.17.2 crate; set --hashbrown.")
    tmp=WORK/"tmp";tmp.mkdir(parents=True,exist_ok=True)
    env=dict(os.environ,TMPDIR=str(tmp))
    def run(*argv):subprocess.run(argv,env=env,check=True,cwd=ROOT)
    for i in range(5):
        run("g++","-O2","-DNDEBUG","-std=c++20",f"-DPROVIDER={i}","-I"+str(boost),"-I"+str(SRC),
            "-I"+str(SRC/f"emhash-{EMILIB}/include"),HERE/"native.cpp","-o",WORK/f"native-{i}")
    run("rustc","--edition=2024","--crate-type=rlib","--crate-name","hashbrown","--cfg",'feature="inline-more"',
        "-Copt-level=2",crate/"src/lib.rs","-o",WORK/"libhashbrown.rlib")
    run("rustc","--edition=2021","--cfg","fold_control","--extern","hashbrown="+str(WORK/"libhashbrown.rlib"),
        "-Copt-level=2",HERE/"native.rs","-o",WORK/"hashbrown")
    run("rustc","--edition=2021","-Copt-level=2",HERE/"native.rs","-o",WORK/"rust")
    records=entries()
    for exe,indices in (("native-1",[2]),("native-2",[0,1]),("native-3",[3]),("native-4",[3]),("hashbrown",[4,0,1])):
        (WORK/(exe+".licenses.json")).write_text(json.dumps(dict(scope="Third-party table implementations in this native benchmark control",components=[records[i] for i in indices]),sort_keys=True,indent=2)+"\n")

if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("action",choices=["prepare","build"])
    p.add_argument("--boost-include",type=Path,default=ROOT/".build/http-portfolio/deps/usr/include");p.add_argument("--hashbrown",type=Path)
    args=p.parse_args()
    if args.action=="prepare":prepare()
    else:build(args)
