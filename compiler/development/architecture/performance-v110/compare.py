#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 Muhammad H. Ali
# SPDX-License-Identifier: MIT
"""Run with BEFORE_CLYTHC AFTER_CLYTHC FRESH_WORKDIR on Linux. No suite results are changed."""
import json
import os
from pathlib import Path
import random
import statistics as st
import subprocess
import sys

here = Path(__file__).resolve().parent
sources = here.parents[3] / "benchmarks/clyth"
before, after, work = map(lambda arg: Path(arg).absolute(), sys.argv[1:])
work.mkdir(parents=True)
os.chdir(work)
variants = ["before", "after"]
for variant, compiler in zip(variants, [before, after]):
    for name, src in [("workload", sources / "matched/workload.clyth"),
                      ("collections", sources / "collections.clyth"),
                      ("local", here / "local.clyth")]:
        dest = variant + "-" + name
        subprocess.run([compiler, "build", src, "--emit-llvm", dest + ".ll", "-o", dest], check=True)

cpus = sorted(os.sched_getaffinity(0))
cpu = cpus[min(6, len(cpus) - 1)]
os.sched_setaffinity(0, {cpu})
result = {}
checks = {}
rng = random.Random(133)
for i in range(32):
    order = variants[:]
    rng.shuffle(order)
    for v in order:
        def add(key, value):
            result.setdefault(key, {}).setdefault(v, []).append(value)

        for line in subprocess.check_output(["./" + v + "-workload"], text=True).splitlines():
            k, t, n, check = line.split()
            assert checks.setdefault(k, (n, check)) == (n, check), (v, k, n, check)
            if k.startswith(("map", "set", "text", "record", "vector", "sort", "list.")):
                add(k, int(t) / int(n))
        t, total = map(int, subprocess.check_output(["./" + v + "-local"]).split())
        assert total == 2500775000
        add("local.read", t / 200000)
        for op, k in [(2, "vector"), (8, "sort"), (4, "map.replace"), (5, "set.miss"), (12, "collision")]:
            Path("case.input").write_text(f"{op} 16384 173 10\n")
            output = subprocess.check_output(["./" + v + "-collections"], text=True)
            samples = [list(map(int, row.split())) for row in output.splitlines()]
            assert len(samples) == 10 and all(n == total == 16384 for ns, n, total in samples)
            add(k + "-first", samples[0][0] / 16384)
            add(k + "-warm", st.median(t for t, _, _ in samples[1:]) / 16384)
Path("observations.json").write_text(json.dumps(dict(cpu=cpu, checks=checks, trials=result), indent=2))
print("Nanoseconds per item (before, after), median of 32 paired trials")
for key, times in result.items():
    assert all(len(times[v]) == 32 for v in variants)
    print(key, *[round(st.median(times[v]), 3) for v in variants])
