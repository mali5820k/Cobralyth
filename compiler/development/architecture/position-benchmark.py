#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 Muhammad H. Ali
# SPDX-License-Identifier: MIT
"""Compare runtime-sized, collectively reclaimed Position batches."""
import argparse
import json
import os
from pathlib import Path
import random
import re
import statistics
import subprocess

from build import AREA, HERE, write_json


def replace_once(text, old, new):
    if text.count(old) != 1:
        raise ValueError(f"unexpected Position probe IR for {old!r}")
    return text.replace(old, new)


def edit_function(text, name, transform):
    function = re.compile(r"^define [^\n]*@" + re.escape(name) + r"\([^\n]*\n.*?^}", re.M | re.S)
    changed, count = function.subn(lambda match: transform(match[0]), text)
    if count != 1:
        raise ValueError(f"expected one generated body for {name}")
    return changed


def allocation_variant(raw, arena, audit):
    # Redirect only the scalar Position allocation and matching drop. The
    # directory, field stores, later read pass and failure edges are shared.
    # The C harness owns the arena and releases it after the function returns.
    assert "%T.Position = type {i32, i32}" in raw
    empty_drop = "define internal void @drop.Position(ptr %base) {\n  ret void\n}"
    assert raw.count(empty_drop) == 1, "Position must have a trivial drop for batch reclamation"
    root = "k.result.positionBatch"
    exported = "f.positionBatch"
    original = "call ptr @malloc(i64 ptrtoint (ptr getelementptr (%T.Position, ptr null, i32 1) to i64))"
    owner = re.search(r"(%o\d+) = " + re.escape(original), raw)
    assert owner
    failure_free = f"  call void @free(ptr {owner[1]})\n"
    cleanup = re.findall(r"^define internal void @(dir\.cleanup\.\d+)\(ptr %d\) \{(?:(?!^}).)*"
                         r"call void @drop\.Position\(ptr %item\)", raw, re.M | re.S)
    assert len(cleanup) == 1

    if arena:
        def place(body):
            body = replace_once(body, original, "call ptr @positionArenaPlace(ptr %arena)")
            body = replace_once(body, failure_free, "")
            return replace_once(body, "i32 %p1) {", "i32 %p1, ptr %arena) {")
        raw = edit_function(raw, root, place)
        raw = edit_function(raw, exported, lambda body: replace_once(
            replace_once(body, "i32 %p1) {", "i32 %p1, ptr %arena) {"),
            f"@{root}(i32 %p0,i32 %p1)", f"@{root}(i32 %p0,i32 %p1, ptr %arena)"))
        raw = edit_function(raw, cleanup[0], lambda body: replace_once(body, " call void @free(ptr %item)\n", ""))
        raw += "\ndeclare ptr @positionArenaPlace(ptr)\n"
    elif audit:
        raw = edit_function(raw, root, lambda body: replace_once(
            replace_once(body, original, original.replace("@malloc", "@positionHeapAlloc")),
            failure_free, failure_free.replace("@free", "@positionHeapFree")))
        raw = edit_function(raw, cleanup[0], lambda body: replace_once(
            body, " call void @free(ptr %item)", " call void @positionHeapFree(ptr %item)"))
        raw += "\ndeclare ptr @positionHeapAlloc(i64)\ndeclare void @positionHeapFree(ptr)\n"

    if audit:
        raw = edit_function(raw, "dir.append", lambda body: replace_once(body, "@d_push(", "@positionAuditPush("))
        raw = edit_function(raw, "storage.drop", lambda body: replace_once(
            body, "@free(ptr %data)", "@positionAuditDirectoryFree(ptr %data)"))
        raw += "\ndeclare void @positionAuditPush(ptr,ptr)\ndeclare void @positionAuditDirectoryFree(ptr)\n"
    entry = "  %code = call i32 @f.main()"
    return edit_function(raw, "clyth_program", lambda body: replace_once(
        body, entry, entry.replace("@f.main", "@positionBenchRun"))) + "\ndeclare i32 @positionBenchRun()\n"


def summarize(samples):
    return {"median": statistics.median(samples),
            "q1": statistics.quantiles(samples, method="inclusive")[0],
            "q3": statistics.quantiles(samples, method="inclusive")[2]}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("checkpoint", type=Path)
    parser.add_argument("--cpu", type=int, default=min(os.sched_getaffinity(0)))
    parser.add_argument("--repetitions", type=int, default=13)
    parser.add_argument("--peer", type=int, help="different physical core for optional lookahead")
    args = parser.parse_args()
    if args.repetitions < 2 or args.cpu not in os.sched_getaffinity(0):
        parser.error("choose an available CPU and at least two repetitions")
    if args.peer is not None:
        siblings = Path(f"/sys/devices/system/cpu/cpu{args.cpu}/topology/thread_siblings_list").read_text().strip()
        primary_core = {cpu for item in siblings.split(",")
                        for pair in [item.split("-")]
                        for cpu in range(int(pair[0]), int(pair[-1]) + 1)}
        if args.peer in primary_core or args.peer not in os.sched_getaffinity(0):
            parser.error("choose an available peer CPU on a different physical core")
    work = args.checkpoint.resolve(strict=True)
    suite = work / "position-batch"
    suite.mkdir(exist_ok=True)
    sdk = work / "clyth-experimental"
    cc = sdk / "libexec/zig-c.sh"
    lib = sdk / "lib"
    env = os.environ | {"TMPDIR": str(work), "ZIG_GLOBAL_CACHE_DIR": str(AREA / "zig-global"),
                        "ZIG_LOCAL_CACHE_DIR": str(AREA / "zig-local"),
                        "CLYTH_ZIG_TARGET": os.uname().machine + "-linux-musl", "CLYTH_PRODUCTION_LTO": "off"}

    def run(*command, **kwargs):
        return subprocess.run(command, cwd=work, env=env, check=True, **kwargs)

    source = suite / "positions.clyth"
    source.write_bytes((HERE / "position-batch.clyth").read_bytes())
    raw = suite / "positions.emitted.ll"
    run(sdk / "bin/clythc", "emit-llvm", source, "-o", raw)
    for arena in (False, True):
        for audit in (False, True):
            variant = ("arena" if arena else "owned") + ("-audit" if audit else "")
            binary = suite / variant
            ir = binary.with_suffix(".ll")
            ir.write_text(allocation_variant(raw.read_text(), arena, audit))
            flags = ["-DCLYTH_POSITION_AUDIT"] if audit else []
            harness = suite / f"{variant}-harness.o"
            run(cc, "-c", *flags, *([] if arena else ["-DCLYTH_POSITION_OWNED"]),
                HERE / "position-batch.c", "-o", harness)
            objects = [harness]
            if arena:
                provider = suite / f"{variant}-provider.o"
                run(cc, "-c", *flags, "-DCLYTH_POSITION_BATCH", HERE / "arena-provider.c", "-o", provider)
                objects.append(provider)
            run(cc, "-g0", "-s", "-Wno-override-module", "-Wl,--gc-sections", ir,
                lib / "platform.o", lib / "standard.o", *objects, lib / "allocator.o", "-o", binary)
            if not audit:
                optimized = binary.with_suffix(".opt.ll")
                run(cc, "-Wno-override-module", "-S", "-emit-llvm", ir, "-o", optimized)
                run(cc, "-Wno-override-module", "-S", ir, "-o", binary.with_suffix(".s"))
                body = optimized.read_text().split("define i64 @f.positionBatch(", 1)[1].split("\n}", 1)[0]
                assert ("@malloc(i64 noundef 8)" in body or "@malloc(i64 8)" in body) == (not arena)
                assert ("@positionArenaPlace(" in body) == arena

    def execute(count, mode, rounds, *, audit=False, latency=False):
        estimate = {"under": count // 2, "exact": count, "over": count * 2, "reuse": count, "lookahead": count}.get(mode, 0)
        binary = ("owned" if mode == "owned" else "arena") + ("-audit" if audit else "")
        values = (f"POSITION_COUNT={count}", f"POSITION_ROUNDS={rounds}", f"POSITION_ESTIMATE={estimate}",
                  f"POSITION_REUSE={int(mode == 'reuse')}", f"POSITION_LATENCY={int(latency)}",
                  f"POSITION_PEER={args.peer + 1 if mode == 'lookahead' else 0}")
        result = run("taskset", "-c", str(args.cpu), "env", *values, suite / binary, capture_output=True, text=True)
        return json.loads(result.stdout)

    counts = (*range(1, 17), 32, 64, 128, 256, 512, 1024)
    sizing = (3, 5, 16, 64, 256, 1024)
    cases = [(n, m) for n in counts for m in ("owned", "current", "exact")]
    cases += [(n, m) for n in sizing for m in ("under", "over", "reuse")]
    lookahead = [(n, "lookahead") for n in (3, 16, 64, 1024)] if args.peer is not None else []
    cases += lookahead
    allocations = {}
    for n, m in cases:
        if m in ("reuse", "lookahead"):
            continue
        record = execute(n, m, 1, audit=True)
        assert record["positionAllocs"] == (n if m == "owned" else 0)
        assert record["positionFrees"] == record["positionAllocs"]
        assert (record["blockAllocs"] > 0) == (m != "owned")
        allocations[f"{n}/{m}"] = record
    write_json(suite / "allocations.json", allocations)
    for n in counts:
        reference = allocations[f"{n}/owned"]
        for m in ("current", "exact", "under", "over"):
            other = allocations.get(f"{n}/{m}")
            if other:
                for field in ("checksum", "directoryGrowths", "peakDirectoryBytes"):
                    assert reference[field] == other[field]

    rng = random.Random(18117)
    totals = {f"{n}/{m}": [] for n, m in cases}
    latency_cases = [(n, mode) for n in sizing for mode in ("owned", "exact", "reuse")]
    latency_cases += lookahead
    latency = {f"{n}/{m}": [] for n, m in latency_cases}
    for _ in range(args.repetitions):
        rng.shuffle(cases)
        for n, mode in cases:
            rounds = max(600, min(50000, 500000 // n))
            totals[f"{n}/{mode}"].append(execute(n, mode, rounds))
        rng.shuffle(latency_cases)
        for n, mode in latency_cases:
            latency[f"{n}/{mode}"].append(execute(n, mode, 5000, latency=True))
        write_json(suite / "samples.json", {"totals": totals, "latency": latency, "cpu": args.cpu, "peer": args.peer})

    report = {}
    for n, m in cases:
        key = f"{n}/{m}"
        reference = totals[f"{n}/owned"]
        assert all(a["checksum"] == b["checksum"] for a, b in zip(totals[key], reference))
        report[key] = {"batchNs": summarize([r["elapsedNs"] / r["rounds"] for r in totals[key]])}
        if key in latency:
            for field in ("p50Ns", "p95Ns", "rssKiB"):
                report[key][field] = summarize([r[field] for r in latency[key]])
            report[key]["prepNs"] = summarize([r["prepNs"] / r["rounds"] for r in latency[key]])
    write_json(suite / "summary.json", report)
    print(suite)


if __name__ == "__main__":
    main()
