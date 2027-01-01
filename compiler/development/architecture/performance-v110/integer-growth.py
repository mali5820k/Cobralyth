#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 Muhammad H. Ali
# SPDX-License-Identifier: MIT
"""Compare two SDKs with the real growing-collection workload, without publishing results."""
import argparse
import json
import os
from pathlib import Path
import re
import statistics
import subprocess
import sys

here = Path(__file__).resolve().parent
repo = here.parents[3]
sys.path.insert(0, str(repo / "benchmarks/harness"))
from common import atomic_json, digest, environment
from runtime_efficiency import collections_case

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("before", type=Path, help="baseline bin/clythc")
parser.add_argument("after", type=Path, help="candidate bin/clythc")
parser.add_argument("output", type=Path)
parser.add_argument("--after-target", type=Path, help="approved candidate target manifest")
parser.add_argument("--peers", type=Path, help="optional existing lifecycle/apps.json")
parser.add_argument("--phases", action="store_true", help="also isolate fill and read time with all four compiler/library pairs")
parser.add_argument("--seconds", type=int, default=5)
parser.add_argument("--pairs", type=int, default=3)
parser.add_argument("--cpu", type=int, default=0)
args = parser.parse_args()
if not (1 <= args.seconds <= 597 and args.pairs >= 1 and args.cpu in os.sched_getaffinity(0)):
    parser.error("invalid duration, pair count or CPU")
out = args.output.resolve()
out.mkdir(parents=True)
env = environment()
records = {}
memory = {}
orders = []
source = repo / "benchmarks/clyth/lifecycle/vector.clyth"
result = dict(cpu=args.cpu, warmup=3, duration=args.seconds, source=digest(source), memory=memory,
              runs=[], programs={})

def run(*argv):
    return subprocess.check_output(argv, cwd=out, env=env, text=True)


def phase_comparison():
    # This diagnostic uses the same source loops. Capture the boundaries
    # into scalars so the console is never called inside the timed batch.
    text, main = source.read_text().split("int32 main(){")
    assert "if(!batch(seed, kind))" in main
    for variable in ("k", "j"):
        marker = f"        {variable}=0;"
        assert text.count(marker) == 1
        text = text.replace(marker, "        filled=monotonicNanos();\n" + marker)
    assert text.count("        return true;") == 2
    text = text.replace("        return true;", "        checked=monotonicNanos(); return true;")
    probe = out / "phases.clyth"
    probe.write_text("uint64 filled=0; uint64 checked=0;\n" + text + """
int32 main() {
    int32 kind=2;
    while (kind<=3) {
        int32 seed=173;
        while (seed<2173) {
            uint64 start=monotonicNanos();
            if (!batch(seed,kind)) { return 1; }
            uint64 done=monotonicNanos();
            emitNumber(kind); emitByte(32);
            emitUnsigned(filled-start); emitByte(32);
            emitUnsigned(checked-filled); emitByte(32);
            emitUnsigned(done-checked); emitByte(10);
            seed=seed+1;
        }
        kind=kind+1;
    }
    return 0;
}
""")
    result["phase_ns"] = {}
    for compiler, driver in (("before", args.before.resolve()), ("after", args.after.resolve())):
        for library, target in targets.items():
            label = f"{compiler}-compiler-{library}-library"
            binary = out / label
            run(driver, "build", probe, "--target-library", target, "-o", binary)
            rows = run("taskset", "-c", str(args.cpu), binary).splitlines()
            assert len(rows) == 4000
            for code, kind in ((2, "map"), (3, "set")):
                data = [list(map(int, row.split()[1:])) for row in rows if row.startswith(f"{code} ")]
                assert len(data) == 2000 and all(len(row) == 3 for row in data)
                result["phase_ns"][label + "-" + kind] = data
                print(label, kind, "median ns for fill, read, release+return",
                      *map(statistics.median, zip(*data[80:])), flush=True)


targets = {}
for name, driver in (("before", args.before.resolve()), ("after", args.after.resolve())):
    sdk = driver.parents[1]
    folder = out / name
    folder.mkdir()
    target = args.after_target.resolve() if name == "after" and args.after_target else sdk / "target-library.json"
    targets[name] = target.resolve()
    flags = ["--target-library", target] if name == "after" and args.after_target else []
    program, ir = folder / "lifecycle", folder / "program.ll"
    run(driver, "build", source, *flags, "--emit-llvm", ir, "-o", program)
    records[name] = {"run": [str(program)]}
    result["programs"][name] = dict(frontend=digest(sdk / "libexec/frontend"), target=digest(target),
                                    executable=digest(program))
    run(driver, "build", here / "integer-growth.clyth", *flags, "-o", folder / "check")
    observed = run(folder / "check")
    assert len(observed.splitlines()) == 100000
    orders.append(observed)

    # Audit one complete batch, excluding the clock, arguments and histogram.
    # The normal run above still validates every value on every iteration.
    text = re.sub(r'@(malloc|calloc|realloc|free)\(', r'@probe_\1(', ir.read_text())
    text, n = re.subn(r'(?m)^  %r\d+ = call .*@k.result.batch\(.*$',
                      r'  call void @start_batch()\n\g<0>\n  call void @end_batch()', text)
    assert n == 1
    audited = folder / "audit.ll"
    audited.write_text(text + '\ndeclare void @start_batch()\ndeclare void @end_batch()\n')
    lib = sdk / "lib"
    assert digest(target.resolve().parent / "native") == digest(lib / "standard.o")
    run(sdk / "libexec/zig-c.sh", "-g0", "-Wno-override-module", "-Wl,--gc-sections",
        audited, here / "integer-allocation.c", lib / "platform.o", lib / "standard.o",
        lib / "allocator.o", "-o", folder / "audit")
    memory[name] = {}
    for i, kind in enumerate(("vector", "map", "set"), 1):
        counts = list(map(int, run(folder / "audit", "1", str(i)).split()))
        assert len(counts) == 4 and counts[0] == counts[1]
        memory[name][kind] = counts
    print(name, result["programs"][name], memory[name], flush=True)
assert orders[0] == orders[1], "iteration order differs"
if args.phases:
    phase_comparison()
for kind, after in memory["after"].items():
    assert all(a <= b for a, b in zip(after, memory["before"][kind])), kind
if args.peers:
    apps = json.loads(args.peers.read_text())
    for lane in ("java", "csharp"):
        records[lane] = apps[lane]
        result["programs"][lane] = {key: apps[lane][key] for key in ("version", "executable_sha256")}
for pair in range(args.pairs):
    for kind in ("map", "set", "vector"):
        lanes = list(records) if kind != "vector" else ["before", "after"]
        for lane in lanes[::1 if pair % 2 == 0 else -1]:
            folder = out / f"{pair}-{kind}-{lane}"
            folder.mkdir()
            rec = collections_case(lane, records[lane], args.seconds, args.cpu, env, folder, kind)
            assert rec["process_exit"] == 0 and len(rec["series"]) == args.seconds
            atomic_json(folder / "measurement.json", rec)
            row = dict(pair=pair, kind=kind, lane=lane, rate=rec["operations_per_second"],
                       rss_kib=rec["rss_median_kib"])
            result["runs"].append(row)
            atomic_json(out / "observations.json", result)
            print(pair, kind, lane, round(row["rate"]), row["rss_kib"], flush=True)
for kind in ("map", "set", "vector"):
    for lane in records:
        values = [r["rate"] for r in result["runs"] if r["lane"] == lane and r["kind"] == kind]
        if values:
            print(kind, lane, "median/min/max", *(round(f(values)) for f in (statistics.median, min, max)))
