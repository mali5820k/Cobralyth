# SPDX-FileCopyrightText: 2022 Muhammad H. Ali (mali5820k)
# SPDX-License-Identifier: MIT
"""Measure allocations across a rehash and optionally audit every allocation failure."""
import argparse
import json
import os
import re
import subprocess
from pathlib import Path

parser = argparse.ArgumentParser()
parser.add_argument("compiler", type=Path)
parser.add_argument("out", type=Path)
parser.add_argument("--failures", action="store_true")
args = parser.parse_args()
root = Path(__file__).resolve().parents[3]
src = root/'benchmarks/c/matched'
cli = args.compiler.resolve(strict=True)
prefix = cli.parents[1]
out = args.out.resolve()
out.mkdir(parents=True, exist_ok=True)
env = dict(os.environ, TMPDIR=str(out), ZIG_GLOBAL_CACHE_DIR=str(out/"zig-global"),
           ZIG_LOCAL_CACHE_DIR=str(out/"zig-local"), CLYTH_ZIG=str(next(prefix.glob("zig/*/*/zig"))),
           CLYTH_ZIG_TARGET=os.uname().machine+"-linux-musl", CLYTH_PRODUCTION_LTO="off", CLYTH_ZIG_STATIC="1")
cc = prefix/"libexec/zig-c.sh"
def build(*argv):
    subprocess.run(argv, cwd=out, env=env, check=True)
def wrap(obj, dst, count=False):
    renames = []
    for symbol in ["malloc","calloc","realloc","free"]:
        impl = "count_"+symbol if count and symbol in {"malloc","calloc"} else "__wrap_"+symbol
        renames.extend(["--redefine-sym",symbol+"="+impl])
    build("objcopy",*renames,obj,dst)
build(cli,"build",root/"benchmarks/clyth/matched/relocation.clyth","--emit-llvm","probe.ll","-o","release")
build(cc,"-O2","-g0","-ffunction-sections","-fdata-sections","-Wno-override-module","-c","probe.ll","-o","input.o")
wrap("input.o","program.o",True)
for obj in ["platform.o","standard.o"]:
    wrap(prefix/"lib"/obj,obj)
build(cc,"-O2","-g0","-Wl,--gc-sections","program.o","platform.o","standard.o",
      root/"compiler/conformance/audit.c",src/"relocation-audit.c","-o","audit")
def observe(label, data, overrides=None):
    p = subprocess.run([out/"audit"], input=data, capture_output=True, cwd=out, env=env|(overrides or {}))
    log = p.stderr.decode()
    (out/(label+".log")).write_text(log)
    if "CLEANUP live=0 acquired=0 released=0 attempts=0" not in log.splitlines():
        raise RuntimeError(f"unbalanced shutdown in {label}: {log}")
    m = re.search(r"REQUESTS size17=(\d+) size37=(\d+)",log)
    if not m:
        raise RuntimeError(f"missing allocation counts in {label}")
    return p.returncode, [int(m[1]),int(m[2])]
result = {}
for label,mode in [("unchanged",b"n"),("reserve",b"r")]:
    rc, result[label] = observe(label,mode)
    if rc: raise RuntimeError(f"{label} exited {rc}")
result["delta"] = [a-b for a,b in zip(result["reserve"],result["unchanged"])]
if args.failures:
    for family in ["DESCRIPTOR","REALLOC"]:
        for ordinal in range(1,1000):
            rc,_ = observe(f"{family}-{ordinal}",b"r",{f"CLYTH_AUDIT_FAIL_{family}_AT":str(ordinal)})
            if rc == 0:
                result[family.lower()+"_failure_exits"] = ordinal-1
                break
            if rc != 1: raise RuntimeError(f"{family} allocation {ordinal} exited {rc}")
        else: raise RuntimeError(f"{family} allocation sweep did not terminate")
(out/"results.json").write_text(json.dumps(result,indent=2)+"\n")
print(result)
