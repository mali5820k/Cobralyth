# SPDX-FileCopyrightText: 2022 Muhammad H. Ali (mali5820k)
# SPDX-License-Identifier: MIT
"""Compare Clyth's private managed keys with both eligible native CC layouts."""
import argparse
import hashlib
import itertools
import json
import os
from pathlib import Path
from statistics import median
import subprocess

parser = argparse.ArgumentParser()
parser.add_argument("cli", type=Path)
parser.add_argument("output", type=Path)
parser.add_argument("--rounds", type=int, default=12)
parser.add_argument("--cpu", type=int, default=min(os.sched_getaffinity(0)))
parser.add_argument("--large",action="store_true",help="run the 262,144-key managed-record workload")
args = parser.parse_args()
sizes = [262144] if args.large else [2048,16384]
if args.rounds < 6 or args.rounds % 6:
    parser.error("round count must be a positive multiple of six")
cli = args.cli.resolve(strict=True)
release = cli.parents[1]
root = Path(__file__).resolve().parents[3]
c_source = root/'benchmarks/c/matched'
clyth_source = root/'benchmarks/clyth/matched'
out = args.output.resolve()
out.mkdir(parents=True, exist_ok=True)
cache = out / ".build/clythc"
env = os.environ | dict(TMPDIR=str(out), ZIG_GLOBAL_CACHE_DIR=str(cache/"zig-global"),
                        ZIG_LOCAL_CACHE_DIR=str(cache/"zig-local"), CLYTH_PRODUCTION_LTO="off",
                        CLYTH_ZIG_TARGET=os.uname().machine+"-linux-musl", CLYTH_ZIG_STATIC="1",
                        CLYTH_ZIG=str(next(release.glob("zig/*/*/zig"))))
commands = [[cli, "build", clyth_source/('record-large.clyth' if args.large else 'record-layout.clyth'), "--emit-llvm", "records.ll", "-o", "clyth"]]
programs = ["clyth", "cc-inline", "cc-pointer"]
for name in programs[1:]:
    commands.append([release/"libexec/zig-c.sh", "-O2", "-g0", "-s", "-ffunction-sections",
                     "-fdata-sections", "-Wl,--gc-sections", "-I"+str(root/"third-party/cc"),
                     "-I"+str(root/"third-party/rapidhash"), "-DINLINE_KEYS="+str(int(name=="cc-inline")),
                     c_source/('record-large.c' if args.large else 'record-layout.c'), "-o", name])
for command in commands:
    subprocess.run(command, cwd=out, env=env, check=True)
os.sched_setaffinity(0, {args.cpu})
orders = list(itertools.permutations(programs))
samples = []
for trial in range(-1, args.rounds):
    for label in orders[trial % len(orders)]:
        rows = subprocess.check_output([out/label], cwd=out, env=env, text=True).splitlines()
        expected = [(name, n * (2 if name=="mixed" else 1), n)
                    for n in sizes for name in ["insert", "copy", "mixed", "remove", "map_insert", "map_copy", "map_get_copy"]]
        checks = []
        for row in rows:
            phase, elapsed, count, checksum = row.split()
            checks.append((phase, int(count), int(checksum)))
            if int(elapsed) <= 0:
                raise ValueError(row)
            if trial >= 0:
                samples.append(dict(round=trial, program=label, phase=phase, size=int(checksum),
                                    operations=int(count), ns=int(elapsed)))
        if checks != expected:
            raise ValueError((label, checks))
summary = {}
for size in sizes:
    for phase in ["insert", "copy", "mixed", "remove", "map_insert", "map_copy", "map_get_copy"]:
        values = {name: median(s["ns"]/s["operations"] for s in samples if s["size"]==size and
                               s["phase"]==phase and s["program"]==name) for name in programs}
        summary[f"{size}/{phase}"] = values
        print(f"{size:5d} {phase:7s}", " ".join(f"{name} {v:.2f}" for name,v in values.items()), "ns/op")
inputs = [cli, release/"libexec/frontend", release/"lib/platform.o", release/"lib/standard.o",*(release/"lib").glob("allocator.o"), 
          c_source/('record-large.c' if args.large else 'record-layout.c'), clyth_source/('record-large.clyth' if args.large else 'record-layout.clyth'), root/"third-party/cc/cc.h",
          root/"third-party/rapidhash/rapidhash.h", out/"records.ll", *[out/p for p in programs]]
(out/"results.json").write_text(json.dumps(dict(cpu=args.cpu, orders=orders, rounds=args.rounds,
    commands=[[str(x) for x in cmd] for cmd in commands], summary=summary, measurements=samples,
    sha256={str(p):hashlib.sha256(p.read_bytes()).hexdigest() for p in inputs}), indent=2)+"\n")
