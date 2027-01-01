#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 Muhammad H. Ali
# SPDX-License-Identifier: MIT
"""Measure matched Path lifecycles using a verified architecture build."""
import argparse
import os
from pathlib import Path
import random
import shutil
import statistics
import struct
import subprocess

from build import AREA, HERE, NESTED_PATH, nested_path_audit, write_json


def program(count, arena, phased):
    lines = ["int32 pathSample(int32 seed) {"]
    if arena and count:
        lines.append("MemoryArena arena=new MemoryArena();")
    init = "arenaPath(arena,0)" if arena else "new Path(0)"
    for i in range(count):
        lines.append(f"Path path{i}={init};")
    if phased:
        lines.append("uint64 constructed=monotonicNanos();")
    lines.append("int32 checksum=0;")
    for i in range(count):
        lines.append(f"""
    view<Path> first{i}=path{i};
    view<Path> second{i}=path{i};
    view<PathChild> writer{i}=first{i}.child;
    view<PathChild> reader{i}=second{i}.child;
    view<Vector<Position>> positions{i}=writer{i}.positions;
    view<Vector<Position>> observed{i}=reader{i}.positions;
    positions{i}.push(new Position());
    view<Position> added{i}=positions{i}[1];
    added{i}.x=seed;
    if (observed{i}.size()!=2) {{ return -1; }}
    checksum=checksum+second{i}.labels.get(1)+observed{i}.size()+observed{i}[1].x+2;
""")
    if phased:
        lines.append("uint64 used=monotonicNanos();")
    lines.extend(("return checksum;", "}", "int32 main() { return 0; }"))
    return (NESTED_PATH if count else "") + "\n".join(lines) + "\n"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("checkpoint", type=Path)
    parser.add_argument("--cpu", type=int, default=min(os.sched_getaffinity(0)))
    parser.add_argument("--rounds", type=int, default=100000)
    parser.add_argument("--repetitions", type=int, default=15)
    args = parser.parse_args()
    if args.repetitions < 2 or not 1 <= args.rounds <= 1000000:
        parser.error("use at least two repetitions and 1 to 1000000 rounds")
    if args.cpu not in os.sched_getaffinity(0):
        parser.error("choose a CPU within the current process affinity")
    slots = 128 // (3 * struct.calcsize("P"))
    work = args.checkpoint.resolve(strict=True)
    suite = work / "nested-path-benchmark"
    suite.mkdir(exist_ok=True)
    write_json(suite / "project.json", {"Build": {"ModuleSemantics": "share-by-default"}})
    sdk = work / "clyth-experimental"
    exe = sdk / "bin/clythc"
    cc = sdk / "libexec/zig-c.sh"
    provider = work / "arena-uninstrumented.o"
    manifest = work / "arena-target/manifest.json"
    env = os.environ | {"TMPDIR": str(work), "ZIG_GLOBAL_CACHE_DIR": str(AREA / "zig-global"),
                        "ZIG_LOCAL_CACHE_DIR": str(AREA / "zig-local"),
                        "CLYTH_ZIG_TARGET": os.uname().machine + "-linux-musl", "CLYTH_PRODUCTION_LTO": "off"}

    def run(*command, **kwargs):
        return subprocess.run(command, cwd=work, env=env, check=True, **kwargs)

    def execute(binary, rounds):
        count, _, phase = binary.stem.split("-")
        return run("taskset", "-c", str(args.cpu), "env", f"CLYTH_PATH_TRIAL_ROUNDS={rounds}",
                   f"CLYTH_PATH_TRIAL_BATCH={count}", f"CLYTH_PATH_TRIAL_PHASES={int(phase == 'phases')}",
                   binary, capture_output=True, text=True)

    harness = suite / "harness.o"
    audit_harness = suite / "audit-harness.o"
    run(cc, "-c", HERE / "path-benchmark.c", "-o", harness)
    run(cc, "-DCLYTH_PATH_BENCH_AUDIT", "-c", HERE / "path-benchmark.c", "-o", audit_harness)
    lib = sdk / "lib"
    native = suite / "target-native.o"
    shutil.copyfile(manifest.with_name("native"), native)
    counts = (1, 2, 3, 4, 5, 6, 8, 12, 16)
    binaries = {}
    for count in (0, *counts):
        for arena in ((False, True) if count else (False,)):
            for phased in ((False, True) if count else (True,)):
                label = f"{count}-{'arena' if arena else 'owned'}-{'phases' if phased else 'total'}"
                binary = suite / label
                source = binary.with_suffix(".clyth")
                emitted = binary.with_suffix(".emitted.ll")
                ir = binary.with_suffix(".ll")
                source.write_text(program(count, arena, phased))
                run(exe, "emit-llvm", source, "-o", emitted, "--target-library", manifest)
                raw = emitted.read_text()
                entry = "define i32 @clyth_program() {\n  %code = call i32 @f.main()"
                assert raw.count(entry) == 1
                raw = raw.replace(entry, "declare i32 @pathBenchRun()\n" +
                                  entry.replace("@f.main()", "@pathBenchRun()"))
                if phased:
                    raw = raw.replace("@clyth_nativeMonotonicNanos()", "@pathBenchTick()")
                ir.write_text(raw)
                run(cc, "-g0", "-s", "-Wno-override-module", "-Wl,--gc-sections", ir,
                    lib / "platform.o", native, harness, provider, lib / "allocator.o", "-o", binary)
                binaries[count, arena, phased] = binary
                execute(binary, 100)
                if not phased:
                    audit = binary.with_suffix(".audit")
                    nested_path_audit(run, cc, work, sdk, ir, audit, arena,
                                      extra_objects=(harness if arena else audit_harness,))
                    evidence = execute(audit, 1).stderr
                    assert f"vector={count*2}/{count*2} map={count}/{count}" in evidence, evidence
                    assert f"child drops={count}" in evidence, evidence
                    if arena:
                        blocks = (count + slots - 1) // slots
                        assert f"blocks={blocks} freed={blocks} reservations={count}" in evidence, evidence
                    binary.with_suffix(".alloc.txt").write_text(evidence)
                    if count in (1, 5, 6):
                        run(cc, "-Wno-override-module", "-S", "-emit-llvm", ir, "-o", binary.with_suffix(".opt.ll"))
                        run(cc, "-Wno-override-module", "-S", ir, "-o", binary.with_suffix(".s"))

    run(cc, "-S", "-emit-llvm", HERE / "arena-provider.c", "-o", suite / "provider.opt.ll")
    run(cc, "-S", HERE / "arena-provider.c", "-o", suite / "provider.s")
    samples = {binary.name: [] for binary in binaries.values()}
    schedule = list(binaries.values())
    rng = random.Random(1701)
    for _ in range(args.repetitions):
        rng.shuffle(schedule)
        for binary in schedule:
            line = execute(binary, args.rounds).stdout
            rounds, checksum, *times = map(int, line.split())
            assert rounds == args.rounds
            samples[binary.name].append({"checksum": checksum, "nsPerBatch": [time / rounds for time in times]})
        write_json(suite / "samples.json", {"rounds": args.rounds, "cpu": args.cpu, "samples": samples})
    summary = {}
    for label, trials in samples.items():
        assert len({trial["checksum"] for trial in trials}) == 1
        times = list(zip(*(trial["nsPerBatch"] for trial in trials)))
        summary[label] = [{"median": statistics.median(t), "min": min(t), "max": max(t),
                           "q1": statistics.quantiles(t, method="inclusive")[0],
                           "q3": statistics.quantiles(t, method="inclusive")[2]} for t in times]
    write_json(suite / "summary.json", summary)
    print(suite)


if __name__ == "__main__":
    main()
