#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 Muhammad H. Ali
# SPDX-License-Identifier: MIT
"""Independent copy, mutation and transfer across allocator size boundaries."""
import json
import os
from pathlib import Path
import random
from statistics import median
import subprocess
import sys

before, after, work = (Path(p).absolute() for p in sys.argv[1:])
source = Path(__file__).with_suffix('.clyth').resolve()
work.mkdir(parents=True)
for name, cc in [('before', before), ('after', after)]:
    subprocess.run([cc, 'build', source, '--emit-llvm', name+'.ll', '-o', name],
                   cwd=work, check=True)
assert (work/'before.ll').read_bytes() == (work/'after.ll').read_bytes()
allowed = sorted(os.sched_getaffinity(0))
cpu = allowed[min(6, len(allowed)-1)]
os.sched_setaffinity(0, {cpu})
rng = random.Random(722)
sizes = [1024, 4096, 8192, 12288, 16384, 20480, 24576, 32768, 65536, 131072]
results = {n: {'before': [], 'after': []} for n in sizes}
for trial in range(24):
    rng.shuffle(sizes)
    for n in sizes:
        (work/'size.input').write_text(str(n))
        order = ['before', 'after']
        rng.shuffle(order)
        for name in order:
            a, b, c, total = map(int, subprocess.check_output([work/name], cwd=work).split())
            assert total == n*(n+1)//2
            results[n][name].append([a/n, b/n, c/n, (a+b+c)/n])
print('elements | insert | independent copy | verify and drain | combined (before after, ns/item)')
for n, samples in results.items():
    print(n, *(round(median(x[i] for x in samples[name]),3)
               for i in range(4) for name in ('before','after')))
(work/'sizes.json').write_text(json.dumps(dict(cpu=cpu,trials=results),indent=2)+'\n')
