# SPDX-FileCopyrightText: 2022 Muhammad H. Ali (mali5820k)
# SPDX-License-Identifier: MIT
"""Count executed allocation calls and failure-state checks in the already optimized public CLI output."""
from pathlib import Path
from verified_inputs import recorded_digest
import json
import os
import subprocess
import sys
compiler=Path(sys.argv[1]).resolve(strict=True)
run=Path(sys.argv[2]).resolve(strict=True)
prefix=compiler.parents[1]
out=run/'polls'
out.mkdir(exist_ok=True)
report=json.loads((run/'results.json').read_text())
import hashlib
for f in [prefix/'libexec/frontend', prefix/'lib/platform.o',prefix/'lib/standard.o',*(prefix/"lib").glob("allocator.o"),run/'workload.ll']:
    if hashlib.sha256(f.read_bytes()).hexdigest()!=recorded_digest(report['hashes'],f):
        raise SystemExit(f'measurement input changed: {f}')
env=os.environ|dict(TMPDIR=str(out),ZIG_GLOBAL_CACHE_DIR=str(out/'zig-global'),ZIG_LOCAL_CACHE_DIR=str(out/'zig-local'),
    CLYTH_ZIG=str(next(prefix.glob('zig/*/*/zig'))),CLYTH_ZIG_TARGET=os.uname().machine+'-linux-musl',CLYTH_PRODUCTION_LTO='off',CLYTH_ZIG_STATIC='1')
def cmd(*args, **kw): return subprocess.run(args,cwd=out,env=env,check=True,**kw)
cc=prefix/'libexec/zig-c.sh'
cmd(cc,'-O2','-g0','-Wno-override-module','-ffunction-sections','-fdata-sections','-c',run/'workload.ll','-o','original.o')
heap=[]
for name in ('malloc','calloc','realloc','free'):
    heap.extend(['--redefine-sym',f'{name}=observe_{name}'])
cmd('objcopy',*heap,'--redefine-sym','clyth_failed=observe_failure','--redefine-sym','clyth_nativeMonotonicNanos=observe_clock','original.o','wrapped.o')
runtime=[]
for name in ('platform','standard'):
    dest=f'{name}.o'
    cmd('objcopy',*heap,prefix/f'lib/{name}.o',dest)
    runtime.append(dest)
cmd(cc,'-O2','-g0','-Wl,--gc-sections','wrapped.o',Path(__file__).resolve().parents[3]/'benchmarks/c/matched/failure-polls.c',*runtime,*(prefix/'lib').glob('allocator.o'),'-o','probe')
obs=cmd(out/'probe',capture_output=True,text=True)
(out/'stdout.log').write_text(obs.stdout); (out/'stderr.log').write_text(obs.stderr)
expected={r['phase']:(r['operations'],r['checksum']) for r in report['measurements']}
lines=obs.stdout.splitlines()
if 'HEAP live=0' not in obs.stderr.splitlines(): raise ValueError('missing final heap audit')
counts=[tuple(map(int,line.split()[1:])) for line in obs.stderr.splitlines() if line.startswith('POLL ')]
output={}
for row,(count,allocations,reallocations,frees) in zip(lines,counts,strict=True):
    phase,elapsed,n,total=row.split()
    if (int(n),int(total))!=expected[phase] or phase in output: raise ValueError(row)
    output[phase]=dict(checks=count,operations=int(n),checks_per_operation=count/int(n),
                       malloc_calloc_calls=allocations,realloc_calls=reallocations,nonnull_frees=frees)
if expected.keys()!=output.keys(): raise ValueError('missing phases')
(out/'counts.json').write_text(json.dumps(output,indent=2)+'\n')
