#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 Muhammad H. Ali
# SPDX-License-Identifier: MIT
"""Test whether earlier growth changes a later List phase in one binary."""
import json
import os
from pathlib import Path
import random
import statistics
import subprocess
import sys

prefix, work = (Path(arg).resolve() for arg in sys.argv[1:])
sdk, = (prefix / 'lib/clyth/releases').iterdir()
source = (work / 'after-workload.ll').read_text()
assert source.count('call i1 @dense.first.batch(') == 1
key = '  %start = and i1 %fresh,%bounded'
assert source.count(key) == 1
ir = work / 'isolate.ll'
ir.write_text(source.replace(key, '''  %eligible = and i1 %fresh,%bounded
  %mode = call i32 @enable_batch()
  %enabled = icmp ne i32 %mode,0
  %start = and i1 %enabled,%eligible''') + '\ndeclare i32 @enable_batch()\n')
control = work / 'mode.c'
control.write_text('#include <stdlib.h>\nint enable_batch(void){return *getenv("BATCH")==49;}\n')
exe = work / 'isolate'
subprocess.run([sdk/'libexec/zig-c.sh', '-g0', '-Wno-override-module', ir, control,
                sdk/'lib/platform.o', sdk/'lib/standard.o', sdk/'lib/allocator.o', '-o', exe], check=True)
info = json.loads((work/'observations.json').read_bytes())
os.sched_setaffinity(0, {info['cpu']})
rng = random.Random(193)
times = {}
for _ in range(48):
    modes = ['0', '1']
    rng.shuffle(modes)
    for mode in modes:
        output = subprocess.check_output([exe], text=True, env=dict(os.environ, BATCH=mode))
        for row in output.splitlines():
            name, ns, ops, total = row.split()
            assert info['checks'][name] == [ops, total]
            if name.startswith('record_list.') or name=='vector.growth':
                times.setdefault(name, {'0':[], '1':[]})[mode].append(int(ns)/int(ops))
for key, samples in times.items():
    print(key, *(round(statistics.median(samples[k]),3) for k in ('0','1')))
(work/'isolate.json').write_text(json.dumps(times,indent=2)+'\n')
