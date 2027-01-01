#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 Muhammad H. Ali
# SPDX-License-Identifier: MIT
"""Cross the Vector reservation and full-page queue settings in the same application."""
from pathlib import Path
from statistics import median
import json
import os
import random
import subprocess as sp
import sys

work = Path(sys.argv[1]).resolve()
info = json.loads((work/'observations.json').read_bytes())
os.sched_setaffinity(0, {info['cpu']})
if any(k.lower().startswith('mimalloc_') for k in os.environ):
    sys.exit('Unset mimalloc overrides before running the history control.')
rng = random.Random(141)
cases = [(r, b) for r in ('2','0') for b in ('0','1')]
keys = ['vector.growth', 'list.copy', 'record_list.insert', 'record_list.copy', 'record_list.transfer']
samples = {}
for _ in range(48):
    order = cases[:]
    rng.shuffle(order)
    for retain, batch in order:
        env = dict(os.environ, BATCH=batch, MIMALLOC_PAGE_FULL_RETAIN=retain)
        rows = sp.check_output([work/'isolate'],env=env,text=True).splitlines()
        assert len(rows) == len(info['checks'])
        for line in rows:
            key,ns,n,total = line.split()
            assert info['checks'][key] == [n,total]
            if key in keys:
                samples.setdefault(key,{}).setdefault(retain+'/'+batch,[]).append(int(ns)/int(n))
print('retain/reserve',*keys)
for r,b in cases:
    k=r+'/'+b
    print(k,*(round(median(samples[name][k]),3) for name in keys))
(work/'history-control.json').write_text(json.dumps(samples,indent=2)+'\n')
