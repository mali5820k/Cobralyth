# SPDX-FileCopyrightText: 2022 Muhammad H. Ali (mali5820k)
# SPDX-License-Identifier: MIT
"""Matched 1,024 native-thread start/join lifecycles with a checked result."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import platform
import random
import statistics
import subprocess

p=argparse.ArgumentParser(description=__doc__)
p.add_argument('compiler',type=Path)
p.add_argument('out',type=Path)
p.add_argument('--samples',type=int,default=12)
p.add_argument('--cpu',type=int,default=min(os.sched_getaffinity(0)))
a=p.parse_args()
root=Path(__file__).resolve().parent/'routines'
out=a.out.resolve()
out.mkdir(parents=True,exist_ok=True)
cli=a.compiler.resolve()
sdk=cli.parents[1]
env=dict(os.environ,TMPDIR=str(out),ZIG_GLOBAL_CACHE_DIR=str(out/'zig-global'),ZIG_LOCAL_CACHE_DIR=str(out/'zig-local'),
         CLYTH_ZIG_TARGET='x86_64-linux-musl',CLYTH_ZIG_STATIC='1',CLYTH_ZIG=str(next((sdk/'zig/x86_64-linux').glob('*/zig'))))
def run(*argv):
    return subprocess.check_output(argv,env=env,cwd=out)
names=('language','posix','pthread')
for name in names[:2]:
    run(cli,'build',root/(name+'.clyth'),'-o',out/name,'--emit-llvm',out/(name+'.ll'))
run(sdk/'libexec/zig-c.sh','-O2','-g0','-pthread',root/'pthread.c',sdk/'lib/allocator.o','-o',out/'pthread')
rng=random.Random(3377)
samples=[]
for rep in range(a.samples+1):
    order=list(names); rng.shuffle(order)
    row={name:int(run('taskset','-c',str(a.cpu),out/name))/1024 for name in order}
    if rep:samples.append(row)
med={k:statistics.median(row[k] for row in samples) for k in names}
ratios=[r['language']/r['posix'] for r in samples]
boot=sorted(statistics.median(rng.choices(ratios,k=len(ratios))) for _ in range(4000))
report=dict(unit='ns per create, execute and join',cpu=a.cpu,system=platform.platform(),
    native_threads_per_sample=1024,warmup_blocks=1,seed=3377,compiler=str(cli),
    binary_sha256={k:hashlib.sha256((out/k).read_bytes()).hexdigest() for k in names},
    medians=med,paired_language_over_posix_median=statistics.median(ratios),
    paired_median_percentile_bootstrap_95=[boot[100],boot[3899]],samples=samples)
(out/'measurements.json').write_text(json.dumps(report,indent=2)+'\n')
print(json.dumps(med))
