# SPDX-FileCopyrightText: 2022 Muhammad H. Ali (mali5820k)
# SPDX-License-Identifier: MIT
"""Time the migrated release kernels through public clythc and the pinned C toolchain."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import statistics
import subprocess

ROOT = Path(__file__).resolve().parents[3]
c_source=ROOT/'benchmarks/c/kernels'
clyth_source=ROOT/'benchmarks/clyth/kernels'
KERNELS = (
    ("primitives", "P", "lcg", 1_000_000),
    ("strings", "S", "find", 100_000),
    ("hashing", "H", "i64", 100_000),
)


def measure(out, env, pairs, lanes, operations, expected_checksum=None, expected_bytes=None):
    samples = {name: [] for name in lanes}
    for trial in range(-1, pairs):
        order = list(lanes) if trial % 2 == 0 else list(reversed(lanes))
        for label in order:
            row = json.loads(subprocess.check_output(lanes[label], cwd=out, env=env, text=True))
            checksum = row["checksum"] % (1 << 64)
            if expected_checksum is None:
                expected_checksum = checksum
            if checksum != expected_checksum or row["operations"] != operations or row["elapsed_ns"] < 1:
                raise ValueError(f"{label} produced an invalid result: {row}")
            if expected_bytes is not None and row["bytes"] != expected_bytes:
                raise ValueError(f"{label} transferred the wrong number of bytes: {row}")
            if trial >= 0:
                samples[label].append(row["elapsed_ns"] / operations)
    return {
        "operations": operations,
        "checksum": expected_checksum,
        "samples_ns_op": samples,
        "medians_ns_op": {label: statistics.median(times) for label, times in samples.items()},
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("--compiler", type=Path, default=ROOT / "dist/clythc")
    parser.add_argument("--pairs", type=int, default=24)
    args = parser.parse_args()
    if args.pairs < 2 or args.pairs % 2:
        parser.error("select an even pair count of at least two")
    out = args.output.resolve()
    out.mkdir(parents=True, exist_ok=True)
    receipt = out / "results.json"
    if receipt.exists():
        parser.error("choose a fresh output directory")

    cli = args.compiler.resolve(strict=True)
    release = cli.parents[1]
    scratch = out / ".build/clythc"
    scratch.mkdir(parents=True, exist_ok=True)
    env = dict(os.environ, TMPDIR=str(scratch), ZIG_GLOBAL_CACHE_DIR=str(scratch / "zig-global"),
               ZIG_LOCAL_CACHE_DIR=str(scratch / "zig-local"), CLYTH_PRODUCTION_LTO="off")
    fs = ROOT / "packages/native/filesystem/paths.clyth"
    commands = [
        [cli, "build-module", fs, "--name", "fs", "-o", out / "fs.cmod"],
        [cli, "build", clyth_source/'file.clyth', "--module", f"fs={out / 'fs.cmod'}", "-o", out / "io-kernel"],
        [cli, "build", clyth_source/'kernel.clyth', "--emit-llvm", out / "kernel.ll", "-o", out / "clyth"],
        [release / "libexec/zig-c.sh", "-O2", "-g0", "-s", "-I" + str(ROOT / "third-party/rapidhash"),
         c_source/'native_control.c', "-o", out / "cc"],
    ]
    for command in commands:
        subprocess.run(command, cwd=out, env=env, check=True)

    cpu = min(os.sched_getaffinity(0))
    os.sched_setaffinity(0, {cpu})
    groups = {}
    for group, selector, operation, n in KERNELS:
        (out / "kernel.input").write_text(selector + str(n))
        lanes = {"cc": [out / "cc", group, operation, str(n)], "clyth": [out / "clyth"]}
        groups[group] = measure(out, env, args.pairs, lanes, n)
        groups[group]["operation"] = operation

    # The configured cached-I/O workload has a single Clyth lane.
    groups["file-io"] = measure(out, env, args.pairs, {"clyth": [out / "io-kernel"]},
                                100, expected_checksum=409600, expected_bytes=819200)
    groups["file-io"].update(operation="cached-write-read", bytes=819200)
    (out / "cached-write-read.data").unlink()
    files = [cli, release / "libexec/frontend", fs, c_source/'native_control.c', clyth_source/'kernel.clyth',
             clyth_source/'file.clyth', Path(__file__), out / "cc", out / "clyth", out / "fs.cmod", out / "io-kernel"]
    record = {
        "pairs": args.pairs, "warmup_per_lane": 1, "cpu": cpu,
        "commands": [list(map(str, command)) for command in commands],
        "groups": groups, "sha256": {str(f): hashlib.sha256(f.read_bytes()).hexdigest() for f in files},
    }
    receipt.write_text(json.dumps(record, indent=2) + "\n")


if __name__ == "__main__":
    main()
