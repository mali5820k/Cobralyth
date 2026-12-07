# SPDX-FileCopyrightText: 2022 Muhammad H. Ali (mali5820k)
# SPDX-License-Identifier: MIT
"""Compare public-CLI compiler generations with the ordinary optimized C and C++ applications."""
import argparse
from datetime import datetime, timezone
import itertools
import json
import os
from pathlib import Path
import random
import statistics
import subprocess
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from common import BENCH, ROOT, digest, environment, host
from analyze import summary


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('previous', type=Path)
    parser.add_argument('candidate', type=Path)
    parser.add_argument('output', type=Path)
    parser.add_argument('--blocks', type=int, default=24, choices=(8, 24, 48))
    parser.add_argument('--seed', type=int, default=173)
    parser.add_argument('--cpu', type=int, default=min(os.sched_getaffinity(0)))
    parser.add_argument('--sources',type=Path,default=BENCH,help='language source root, including a restored historical benchmark tree')
    args = parser.parse_args()
    if not 0 <= args.seed < 65536 or args.cpu not in os.sched_getaffinity(0):
        parser.error('choose a 16-bit seed and a CPU in the current affinity mask')
    out = args.output.resolve()
    out.mkdir(parents=True, exist_ok=False)
    env = environment()
    machine = host()
    cli = args.previous.resolve(strict=True)
    candidate = args.candidate.resolve(strict=True)
    bench = args.sources.resolve(strict=True)
    source = bench/'clyth/collections.clyth'
    c = bench/'c/collections.c'
    cpp = bench/'cpp/collections.cpp'
    cc = cli.parents[1]/'libexec/zig-c.sh'
    cmds = [[cli,'build',source,'-o',out/'previous'], [candidate,'build',source,'-o',out/'candidate'],
            [cc,'-O2','-g0','-I'+str(ROOT/'third-party/cc'),'-I'+str(ROOT/'third-party/rapidhash'),c,'-o',out/'c'],
            ['g++','-std=c++20','-O2','-DNDEBUG',cpp,'-o',out/'cpp']]
    for cmd in cmds:
        subprocess.run(cmd,cwd=ROOT,env=env,check=True)
    os.sched_setaffinity(0,{args.cpu})
    rng = random.Random(args.seed)
    rows = []
    lanes = ['previous','candidate','c','cpp']
    stats = {}
    for n in (1024,16384):
        orders = list(itertools.permutations(lanes))
        rng.shuffle(orders)
        for block in range(args.blocks):
            (out/'case.input').write_text(f'2 {n} {args.seed} 11\n')
            for pos,lane in enumerate(orders[block % len(orders)]):
                lines = subprocess.check_output([out/lane],cwd=out,env=env,text=True).splitlines()
                values = [list(map(int,line.split())) for line in lines]
                if len(values)!=11 or any(ns<=0 or count!=n or checksum!=n for ns,count,checksum in values):
                    raise ValueError(f'wrong result from {lane}')
                rows.append(dict(n=n,block=block,position=pos,lane=lane,ns=[v[0] for v in values],checksum=n))
        blocks = {k:[statistics.median(r['ns'][4:])/n for r in rows if r['n']==n and r['lane']==k] for k in lanes}
        stats[n] = {k:summary(v) for k,v in blocks.items()}
        stats[n]['candidate_over_previous'] = summary([a/b for a,b in zip(blocks['candidate'],blocks['previous'],strict=True)])
        print(n,{k:round(v['median'],3) for k,v in stats[n].items()},flush=True)
    report = dict(kind='natural-vector-append',schema_version=1,captured_at=datetime.now(timezone.utc).isoformat(),
        cpu=args.cpu,host=machine,seed=args.seed,warmups=4,iterations=7,blocks=args.blocks,
        frontend_sha256={k:digest(p.parents[1]/'libexec/frontend') for k,p in [('previous',cli),('candidate',candidate)]},
        source_sha256={str(p.relative_to(ROOT) if p.is_relative_to(ROOT) else p):digest(p) for p in (c,cpp,source,Path(__file__).resolve(),ROOT/'third-party/cc/cc.h',ROOT/'third-party/rapidhash/rapidhash.h')},
        toolchains={'cpp':subprocess.check_output(['g++','--version'],text=True).splitlines()[0],
            'zig':subprocess.check_output([next(cli.parents[1].glob('zig/*/*/zig')),'version'],text=True).strip()},
        commands=[list(map(str,c)) for c in cmds],executables={k:digest(out/k) for k in lanes},rows=rows,statistics=stats)
    (out/'samples.json').write_text(json.dumps(report,indent=2)+'\n')

if __name__=='__main__':
    main()
