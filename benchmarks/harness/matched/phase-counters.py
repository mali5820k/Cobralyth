# SPDX-FileCopyrightText: 2022 Muhammad H. Ali (mali5820k)
# SPDX-License-Identifier: MIT
"""Measure user-mode work between matching benchmark timestamps in separate diagnostic runs."""
import argparse
import hashlib
import itertools
import json
import os
from pathlib import Path
from verified_inputs import recorded_digest
import statistics
import subprocess

parser = argparse.ArgumentParser()
parser.add_argument("compiler", type=Path)
parser.add_argument("matrix", type=Path, help="completed native_matrix.py or records.py output")
parser.add_argument("output", type=Path)
parser.add_argument("--pairs", type=int, default=6)
parser.add_argument("--allocations", action="store_true", help="count allocator calls and bytes in separate instrumented executables")
parser.add_argument("--native-source", type=Path, help="C source used in the clean run, verified against its recorded digest")
args = parser.parse_args()
release = args.compiler.resolve(strict=True).parents[1]
matrix = args.matrix.resolve()
out = args.output.resolve()
out.mkdir(exist_ok=True, parents=True)
root = Path(__file__).resolve().parents[3]
src = root/'benchmarks/c/matched'
record = json.loads((matrix / "results.json").read_text())
managed = "sha256" in record
hashes = record["sha256" if managed else "hashes"]
ir = matrix / ("records.ll" if managed else "workload.ll")
record_sources = [Path(path).name for path in hashes if Path(path).name in ("record-layout.c", "record-large.c")]
if args.native_source:
    source = args.native_source.resolve(strict=True)
elif managed:
    if len(record_sources) != 1:
        parser.error("managed timing receipt must identify one record control")
    source = src / record_sources[0]
else:
    source = src / "reference.c"
lanes = ["cc-inline", "cc-pointer", "clyth"] if managed else ["cc", "clyth"]
orders = list(itertools.permutations(lanes))
if args.pairs < len(orders) or args.pairs % len(orders):
    parser.error(f"use a positive multiple of {len(orders)} trials for balanced lane ordering")
for file in [release/"libexec/frontend", release/"lib/platform.o", release/"lib/standard.o",*(release/"lib").glob("allocator.o"),
             root/"third-party/cc/cc.h", root/"third-party/rapidhash/rapidhash.h", ir, source]:
    if hashlib.sha256(file.read_bytes()).hexdigest() != recorded_digest(hashes,file):
        raise ValueError(f"inputs differ from clean timings: {file}")
cache = matrix/".build/clythc" if managed else matrix
env = dict(os.environ, TMPDIR=str(out), ZIG_LOCAL_CACHE_DIR=str(cache/"zig-local"),
           ZIG_GLOBAL_CACHE_DIR=str(cache/"zig-global"), CLYTH_ZIG=str(next(release.glob("zig/*/*/zig"))),
           CLYTH_ZIG_STATIC="1", CLYTH_PRODUCTION_LTO="off", CLYTH_ZIG_TARGET=os.uname().machine+"-linux-musl")
cc = release/"libexec/zig-c.sh"
commands = []
def build(*argv):
    commands.append(list(map(str, argv)))
    subprocess.run(argv, cwd=out, env=env, check=True)

flags = ["-O2", "-g0", "-Wno-override-module", "-ffunction-sections", "-fdata-sections"]
includes = ["-I"+str(root/"third-party/cc"), "-I"+str(root/"third-party/rapidhash")]
renames = ["clock_gettime"]
if args.allocations:
    renames += ["malloc", "calloc", "realloc", "free"]
wrapper = src/("phase-allocations.c" if args.allocations else "phase-counters.c")
def instrument(obj, filename):
    renamed = out/filename
    flags = [option for name in renames for option in ("--redefine-sym", f"{name}=observed_{name}")]
    build("objcopy", *flags, obj, renamed)
    return renamed

for lane in lanes:
    if lane != "clyth":
        obj = out/(lane+".o")
        macros = ["-DINLINE_KEYS="+str(int(lane=="cc-inline"))] if managed else []
        build(cc, *flags, *includes, *macros, "-c", source, "-o", obj)
        inputs = [instrument(obj,lane+".observed.o")]
    else:
        standard = instrument(release/"lib/standard.o", "standard.observed.o")
        if args.allocations:
            obj = out/"program.o"
            build(cc,*flags,"-c",ir,"-o",obj)
            inputs = [instrument(obj,"program.observed.o"),instrument(release/"lib/platform.o","platform.observed.o"),standard]
        else:
            inputs = [ir,release/"lib/platform.o",standard]
        inputs.extend((release/"lib").glob("allocator.o"))
    build(cc, *flags, "-Wl,--gc-sections", *inputs, wrapper, "-o", out/lane)

def phase_name(name, checksum):
    return f"{checksum}/{name}" if managed else name
checks = {}
for row in record["measurements"]:
    checksum = row["size" if managed else "checksum"]
    checks[phase_name(row["phase"], checksum)] = (row["operations"], checksum)
events = ["instructions", "cycles", "branches", "branch_misses", "cache_misses"]
if args.allocations:
    events = ["malloc", "calloc", "realloc", "free", "requested_bytes"]
os.sched_setaffinity(0, {record["cpu"]})
samples = []
for trial in range(-1, args.pairs):
    for lane in orders[trial % len(orders)]:
        proc = subprocess.run([out/lane], cwd=out, env=env, capture_output=True, text=True)
        if proc.returncode:
            raise RuntimeError(proc.stderr)
        seen = {}
        counts = proc.stderr.splitlines()
        output = proc.stdout.splitlines()
        if len(counts) != len(output):
            raise ValueError("one PMU interval required per phase")
        for index, (normal, counters) in enumerate(zip(output, counts), 1):
            name, _, count, checksum = normal.split()
            count, checksum = int(count), int(checksum)
            phase = phase_name(name, checksum)
            if phase in seen:
                raise ValueError(f"repeated phase: {phase}")
            seen[phase] = (count, checksum)
            tag, ordinal, *values = counters.split()
            if int(ordinal)!=index:
                raise ValueError(counters)
            interval = {}
            if args.allocations:
                if tag!="ALLOC":
                    raise ValueError(counters)
            else:
                if tag!="PMU":
                    raise ValueError(counters)
                enabled, running = map(int, values[:2])
                values = values[2:]
                if running<=0 or running < 0.98 * enabled:
                    raise RuntimeError(f"incomplete hardware interval in {phase}: {counters}")
                interval = dict(enabled=enabled, running=running)
            if len(values)!=len(events):
                raise ValueError(counters)
            if trial >= 0:
                samples.append(dict(pair=trial, phase=phase, program=lane, operations=count,
                                    **interval, **dict(zip(events, map(int, values)))))
        if seen != checks:
            raise RuntimeError(f"workload checksum mismatch: {lane}")
summary = {}
for phase in checks:
    summary[phase] = {lane: {event: statistics.median(r[event]/r["operations"] for r in samples
                                   if r["phase"]==phase and r["program"]==lane)
                             for event in events} for lane in lanes}
    print(phase, *[f"{event}="+"/".join(f"{summary[phase][lane][event]:.2f}" for lane in ["clyth",*lanes[:-1]])
                   for event in events])
(out/("allocations.json" if args.allocations else "counters.json")).write_text(json.dumps(dict(commands=commands, cpu=record["cpu"], events=events,
    orders=orders, pairs=args.pairs, measurements=samples, per_operation=summary), indent=2)+"\n")
