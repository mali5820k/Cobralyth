#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 Muhammad H. Ali
# SPDX-License-Identifier: MIT
"""Build and time fresh and reused Position batches from Clyth source."""
import argparse
import json
import os
from pathlib import Path
import random
import re
import statistics
import subprocess

from build import AREA, HERE, write_json

ARENA = """
int64 positionBatch(int32 count,int32 seed) {
    MemoryArena arena=new MemoryArena();
    PositionSlice batch=new PositionSlice(arena,count,SEPARATE);
    int32 index=0;
    while (index<count) {
        batch.append(index+seed,index*2-seed);
        index=index+1;
    }
    int64 checksum=0;
    index=0;
    while (index<count) {
        checksum=checksum+cast<int64>(batch.xAt(index))*3+cast<int64>(batch.yAt(index))*5;
        index=index+1;
    }
    return checksum;
}
"""

MAIN = """
int32 main() {
    int32 count=architecturePositionBatchInput(0);
    int32 rounds=architecturePositionBatchInput(1);
    if (count<0 || rounds<=0) { return 1; }
    int32 warm=0;
    while (warm<200 && rounds>200) {
        int64 result=positionBatch(count,warm%31);
        if (result!=cast<int64>(13)*cast<int64>(count)*cast<int64>(count-1)/2-
            cast<int64>(2)*cast<int64>(count)*cast<int64>(warm%31)) { return 2; }
        warm=warm+1;
    }
    int32 i=0;
    int64 checksum=0;
    uint64 start=monotonicNanos();
    while (i<rounds) {
        int32 seed=i%31;
        int64 result=positionBatch(count,seed);
        if (result!=cast<int64>(13)*cast<int64>(count)*cast<int64>(count-1)/2-
            cast<int64>(2)*cast<int64>(count)*cast<int64>(seed)) { return 3; }
        checksum=checksum+result;
        i=i+1;
    }
    uint64 elapsed=monotonicNanos()-start;
    emitUnsigned(elapsed);
    emitText(" ");
    emitUnsigned(cast<uint64>(checksum));
    emitText("\\n");
    return 0;
}
"""


FRESH_ARENA = """    MemoryArena arena=new MemoryArena();
    PositionSlice batch=new PositionSlice(arena,count,SEPARATE);"""
FRESH_OWNED = "    OwnedPositionArray batch=new OwnedPositionArray(count);"
ARENA_REUSE = "bulk-reuse"
OWNED_REUSE = "contiguous-owned-reuse"


def source_program(name):
    if name in ("owned", "grouped-owned", "direct-owned", "deferred-owned"):
        return (HERE / "position-batch.clyth").read_text().split("int32 main()", 1)[0] + MAIN
    owned = name.startswith("contiguous-owned")
    setup = FRESH_OWNED if owned else FRESH_ARENA.replace("SEPARATE", str(name == "per-object").lower())
    if name.endswith("-reuse"):
        loops = ARENA.split(FRESH_ARENA + "\n", 1)[1].split("    return checksum;", 1)[0]
        # Keep the array and its runtime extent visible in both repeated
        # callers. Only the verified ownership and release path differs.
        loops = loops.replace("index+seed", "index+INPUT").replace("index*2-seed", "index*2-INPUT")
        loops = loops.replace("    int64 checksum=0;\n", "").replace("checksum", "result")
        def inline(seed):
            return "\n    batch.rewind();\n" + loops.replace("INPUT", seed)
        return MAIN.replace("    int32 warm=0;", setup + "\n    int32 warm=0;").replace(
            "int64 result=positionBatch(count,warm%31);", "int64 result=0; " + inline("(warm%31)")).replace(
            "int64 result=positionBatch(count,seed);", "int64 result=0; " + inline("seed"))
    return ARENA.replace(FRESH_ARENA, setup) + MAIN


def audited_owned_ir(raw):
    replacements = (
        ("k.status.OwnedPositionArray.constructor", "@malloc(", "@clyth_arch_owned_positions_audit_malloc("),
        ("k.status.OwnedPositionArray.on_free", "@free(", "@clyth_arch_owned_positions_audit_free("),
    )
    for name, old, new in replacements:
        pattern = re.compile(r"^define [^\n]*@" + re.escape(name) + r"\([^\n]*\n.*?^}", re.M | re.S)

        def change(match):
            assert match[0].count(old) == 1, match[0]
            return match[0].replace(old, new)

        raw, count = pattern.subn(change, raw)
        assert count == 1, name
    return raw + ("\ndeclare ptr @clyth_arch_owned_positions_audit_malloc(i64)\n"
                  "declare void @clyth_arch_owned_positions_audit_free(ptr)\n")


def reachable_functions(llvm, root):
    bodies = dict(re.findall(r"^define [^\n]*@([^ (]+)\([^\n]*\n(.*?)^}", llvm, re.M | re.S))
    functions = set()
    visit = [root]
    while visit:
        name = visit.pop()
        if name not in bodies or name in functions:
            continue
        functions.add(name)
        visit.extend(re.findall(r"\bcall [^\n]*?@([^ (]+)\(", bodies[name]))
    return "\n".join(bodies[name] for name in sorted(functions))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("checkpoint", type=Path)
    parser.add_argument("--cpu", type=int, default=min(os.sched_getaffinity(0)))
    parser.add_argument("--repetitions", type=int, default=13)
    parser.add_argument("--output", type=Path, help="separate output directory for this run")
    args = parser.parse_args()
    if args.cpu not in os.sched_getaffinity(0) or args.repetitions < 2:
        parser.error("choose an available CPU and at least two repetitions")
    work = args.checkpoint.resolve(strict=True)
    suite = args.output.resolve() if args.output else work / "bulk-position-benchmark"
    suite.mkdir(exist_ok=True)
    sdk = work / "clyth-experimental"
    cc = sdk / "libexec/zig-c.sh"
    exe = sdk / "bin/clythc"
    target = work / "bulk-position-target/manifest.json"
    env = os.environ | {"TMPDIR": str(work), "ZIG_GLOBAL_CACHE_DIR": str(AREA / "zig-global"),
                        "ZIG_LOCAL_CACHE_DIR": str(AREA / "zig-local"),
                        "CLYTH_ZIG_TARGET": os.uname().machine + "-linux-musl", "CLYTH_PRODUCTION_LTO": "off"}

    def run(*command, **kwargs):
        return subprocess.run(command, cwd=work, env=env, check=True, **kwargs)

    def execute(binary, count, rounds):
        trial = run("taskset", "-c", str(args.cpu), "env", f"CLYTH_BULK_COUNT={count}",
                    f"CLYTH_BULK_ROUNDS={rounds}", binary, capture_output=True, text=True)
        elapsed, checksum = map(int, trial.stdout.split())
        return {"nsPerBatch": elapsed / rounds, "checksum": checksum, "rounds": rounds}, trial.stderr

    def build(source, binary, provider, ir=None, manifest=target):
        export = ("--emit-llvm", ir) if ir else ()
        run(exe, "build", source, "-o", binary, "--target-library", manifest, "--link-object", provider, *export)

    provider = work / "arena-uninstrumented.o"
    audited_provider = work / "arena-provider.o"
    implementations = ["owned", "per-object", "bulk", "contiguous-owned", OWNED_REUSE, ARENA_REUSE]
    manifests = {name: work / f"{layout}-position-target/manifest.json"
                 for name, layout in (("grouped-owned", "grouped"), ("direct-owned", "direct"),
                                      ("deferred-owned", "deferred"))}
    implementations.extend(name for name, manifest in manifests.items() if manifest.is_file())
    for name in implementations:
        source = suite / f"{name}.clyth"
        source.write_text(source_program(name))
        binary = suite / name
        ir = suite / f"{name}.ll"
        manifest = manifests.get(name, target)
        build(source, binary, provider, ir, manifest)
        optimized = ir.with_suffix(".opt.ll")
        run(cc, "-S", "-emit-llvm", "-Wno-override-module", ir, "-o", optimized)
        run(cc, "-S", "-Wno-override-module", ir, "-o", ir.with_suffix(".s"))
        reachable = reachable_functions(optimized.read_text(), "f.main" if name.endswith("-reuse") else "f.positionBatch")
        reserve = "call i64 @clyth_arch_position_slice_reserve("
        advance = "call zeroext i1 @clyth_arch_position_slice_next("
        assert reachable, optimized
        expected_reserve = int(name in ("bulk", "per-object", ARENA_REUSE))
        assert reachable.count(reserve) == expected_reserve, optimized
        expected_advance = int(name == "per-object")
        assert reachable.count(advance) == expected_advance, optimized
        if name == "owned":
            assert re.search(r"call [^\n]*@malloc\(i64(?: noundef)? 8\)", reachable), optimized
        (suite / f"{name}.reachable.ll.txt").write_text(reachable)
        if name in manifests:
            assert "%local.batch = alloca ptr" in ir.read_text()
            assert source.read_bytes() == (suite / "owned.clyth").read_bytes()
            # This lane's grouped, fallback, and cleanup counts are qualified
            # by the separate architecture probes.
            continue
        audit_binary = suite / f"{name}-audit"
        if name.startswith("contiguous-owned"):
            audit_ir = suite / f"{name}.audit.ll"
            audit_ir.write_text(audited_owned_ir(ir.read_text()))
            lib = sdk / "lib"
            run(cc, "-Wno-override-module", "-Wl,--gc-sections", audit_ir, lib / "platform.o",
                lib / "standard.o", audited_provider, lib / "allocator.o", "-o", audit_binary)
        else:
            build(source, audit_binary, audited_provider)
        for count in (0, 1, 3, 32, 257):
            rounds = 3
            trial, audit = execute(audit_binary, count, rounds)
            assert trial["checksum"] == sum(13 * count * (count - 1) // 2 - 2 * count * seed
                                           for seed in range(rounds)) % (1 << 64)
            allocations = int(count > 0) * (1 if name.endswith("-reuse") else rounds)
            if name.startswith("contiguous-owned"):
                expected = f"owned positions allocated={8 * count}\n"
                assert audit.count(expected) == allocations, audit
                assert audit.count("owned positions freed\n") == allocations, audit
            elif name != "owned":
                arenas = 1 if name == ARENA_REUSE else rounds
                assert f"arena acquired={arenas} reclaimed={arenas} " in audit, audit
                assert f"blocks={allocations} freed={allocations} reservations={allocations}" in audit, audit
            if name == "per-object" and count > 0:
                assert f"position cells={count * rounds}\n" in audit, audit
            else:
                assert "position cells=" not in audit, audit
            (suite / f"{name}-{count}.audit.txt").write_text(audit)

    counts = (0, 1, 2, 3, 8, 15, 16, 32, 64, 256, 1024)
    cases = [(count, name) for count in counts for name in implementations]
    rows = {f"{count}/{name}": [] for count, name in cases}
    rng = random.Random(9281)
    for _ in range(args.repetitions):
        rng.shuffle(cases)
        checksums = {}
        for count, name in cases:
            rounds = max(1000, min(150000, 1000000 // max(1, count)))
            trial, stderr = execute(suite / name, count, rounds)
            assert not stderr, stderr
            if count in checksums:
                assert trial["checksum"] == checksums[count]
            checksums[count] = trial["checksum"]
            rows[f"{count}/{name}"].append(trial)
        write_json(suite / "samples.json", {"cpu": args.cpu, "trials": rows})
    report = {}
    for row, trials in rows.items():
        samples = [trial["nsPerBatch"] for trial in trials]
        assert len({trial["checksum"] for trial in trials}) == 1
        q1, _, q3 = statistics.quantiles(samples, method="inclusive")
        report[row] = {"median": statistics.median(samples), "q1": q1, "q3": q3}
    write_json(suite / "summary.json", report)
    print(suite)


if __name__ == "__main__":
    main()
