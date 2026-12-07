# SPDX-FileCopyrightText: 2022 Muhammad H. Ali (mali5820k)
# SPDX-License-Identifier: MIT
"""Compare identical, checked public string searches, on one pinned CPU."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import random
import statistics
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'benchmarks/harness'))
from run import checksum, search_data

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument('artifacts', type=Path)
parser.add_argument('output', type=Path)
parser.add_argument('--candidate', choices=['bench-final','bench-b','bench-pool','bench-flat'], default='bench-final')
parser.add_argument('--cpu', type=int, required=True)
args = parser.parse_args()
area = args.artifacts.resolve()
out = args.output.resolve()
out.mkdir(parents=True, exist_ok=False)
os.sched_setaffinity(0, {args.cpu})
apps = {'public': area/'production-bench', 'receiver': area/'bench', 'candidate': area/args.candidate,
        'c': ROOT/'.build/bench-platform/apps/c/app', 'cpp': ROOT/'.build/bench-platform/apps/cpp/app'}
n = 16384
rows = []
summaries = []
for series, schedule in [('screen', 775), ('confirm', 1125)]:
    rng = random.Random(schedule)
    for seed in (173, 621):
        for name, data in zip(('haystack', 'hit', 'miss'), search_data(seed)):
            (out/(name+'.bin')).write_bytes(data)
        for case, op, control in [('string.counted_search', 16, 'cpp'), ('string.find', 6, 'c')]:
            (out/'case.input').write_text(f'{op} {n} {seed} 20\n')
            expected = checksum(case, n, seed)
            lanes = ['public', 'receiver', 'candidate', control]
            blocks = {lane: [] for lane in lanes}
            for block in range(9):
                rng.shuffle(lanes)
                for lane in lanes:
                    result = subprocess.check_output([apps[lane]], cwd=out, text=True, timeout=15)
                    samples = [list(map(int, line.split())) for line in result.splitlines()]
                    if len(samples)!=20 or not all(count==n and total==expected for _,count,total in samples):
                        raise RuntimeError((case,lane,samples))
                    ns = [time for time,_,_ in samples]
                    rows.append(dict(series=series, seed=seed, case=case, lane=lane, block=block,
                                     ns=ns, count=n, checksum=expected))
                    blocks[lane].append(statistics.median(ns[4:])/n)
            for lane in lanes:
                ratios = [a/b for a,b in zip(blocks[lane], blocks[control])]
                summaries.append(dict(series=series, seed=seed, case=case, lane=lane, control=control,
                                      median_ns=statistics.median(blocks[lane]),
                                      paired_ratio=statistics.median(ratios),
                                      ratio_iqr=statistics.quantiles(ratios,n=4,method='inclusive')[::2]))
            print(series,seed,case,{lane:round(statistics.median(blocks[lane]),3) for lane in lanes},flush=True)
(out/'measure.json').write_text(json.dumps(dict(cpu=args.cpu, warmups=4, blocks=9, repetitions=20,
    machine=os.uname().machine, hashes={lane:hashlib.sha256(path.read_bytes()).hexdigest() for lane,path in apps.items()},
    summaries=summaries,rows=rows),indent=2)+'\n')
