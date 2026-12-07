# SPDX-FileCopyrightText: 2022 Muhammad H. Ali (mali5820k)
# SPDX-License-Identifier: MIT
"""Sorting-only comparison. Input generation, restoration and verification are outside timing."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import platform
import random
import statistics
import struct
import subprocess

ROOT = Path(__file__).resolve().parents[2]
AREA = ROOT / '.build/sort-study'
BASELINE = 'clyth-v1.0.0-57ee75718de667ac792f4d2b010745b15d1a0909f36c6c7dc4cac5faa93a433e'
def compiler():
    return Path(os.environ.get('SORT_CLYTHC',ROOT/'dist/releases'/BASELINE/'bin/clythc')).resolve(strict=True)

LANES = ['glidesort', 'driftsort', 'ipnsort', 'quadsort', 'introsort']
KINDS = ['int32', 'record', 'string']
SHAPES = ['full', 'narrow', 'duplicates', 'sorted', 'reverse', 'runs', 'organ-pipe', 'sawtooth']
def corpus(n, shape, seed):
    r = random.Random(seed)
    values = [r.randrange(-2**31, 2**31) for _ in range(n)]
    if shape == 'full': return values
    if shape == 'narrow': return [r.randrange(-32768, 32768) for _ in values]
    if shape == 'duplicates': return [r.randrange(-4,4) for _ in values]
    if shape == 'sorted': return sorted(values)
    if shape == 'reverse': return sorted(values, reverse=True)
    if shape == 'runs': return [x for i in range(0,n,128) for x in sorted(values[i:i+128])]
    if shape == 'organ-pipe': return [min(i,n-1-i) for i in range(n)]
    if shape == 'sawtooth': return [(i%97)-48 for i in range(n)]
    raise ValueError(shape)
def words(values):
    return struct.pack('<'+'i'*len(values),*values)
def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()
def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('out',type=Path)
    p.add_argument('--seed',type=int,default=173)
    p.add_argument('--sizes',type=int,nargs='+',default=[1024,16384])
    p.add_argument('--blocks',type=int,default=5)
    p.add_argument('--repeats',type=int,default=4)
    p.add_argument('--cpu',type=int,default=min(os.sched_getaffinity(0)))
    p.add_argument('--ports',action='store_true')
    args=p.parse_args()
    os.sched_setaffinity(0,{args.cpu})
    if args.repeats<2 or args.blocks<1 or min(args.sizes)<1: p.error('invalid trial dimensions')
    args.out.mkdir(parents=True,exist_ok=False)
    rng=random.Random(args.seed)
    lanes=LANES+['radix']
    if args.ports: lanes+=['ports']
    meta=dict(seed=args.seed,sizes=args.sizes,blocks=args.blocks,repeats=args.repeats,
              warmups=1,cpu=args.cpu,platform=platform.platform(),model=next(l.split(':',1)[1].strip() for l in Path('/proc/cpuinfo').read_text().splitlines() if l.startswith('model name')),
              tools={t:subprocess.check_output([t,'--version'],text=True).splitlines()[0] for t in ['rustc','g++','clang']},
              release=compiler().parents[1].name,
              executables={x:digest(AREA/x) for x in ['native','radix']+(['ports'] if args.ports else [])},inputs={})
    summary=[]
    with (args.out/'raw.jsonl').open('x') as log:
        for n in args.sizes:
            for shape in SHAPES:
                data=corpus(n,shape,args.seed)
                case=AREA/'inputs'/str(args.seed)/str(n)/shape
                case.mkdir(exist_ok=True,parents=True)
                (case/'keys.bin').write_bytes(words(data))
                (case/'expected.bin').write_bytes(words(sorted(data)))
                meta['inputs'][f'{n}/{shape}']=digest(case/'keys.bin')
                for k,kind in enumerate(KINDS):
                    choices=[(a,[AREA/'native',str(k),str(i),str(args.repeats)]) for i,a in enumerate(LANES)]
                    if k==0: choices.append(('radix',[AREA/'radix']))
                    if args.ports:
                        from port_cases import extra
                        choices+=extra(AREA,k)
                    samples={a:[] for a,_ in choices}
                    for block in range(args.blocks):
                        rng.shuffle(choices)
                        for a,cmd in choices:
                            config=[args.repeats,k]
                            if args.ports:
                                from port_cases import mode
                                config.append(mode(a))
                            (case/'config.bin').write_bytes(words(config))
                            raw=subprocess.check_output(cmd,cwd=case,text=True,timeout=20)
                            ns=list(map(int,raw.split()))
                            if len(ns)!=args.repeats or min(ns)<0: raise ValueError((a,raw))
                            log.write(json.dumps(dict(n=n,shape=shape,kind=kind,lane=a,block=block,ns=ns))+'\n')
                            samples[a].append(statistics.median(ns[1:])/n)
                        log.flush()
                    summary.extend(dict(n=n,shape=shape,kind=kind,lane=a,ns=statistics.median(v),block_medians=v) for a,v in samples.items())
            print(f'Completed {n} elements, all shapes',flush=True)
    (args.out/'summary.json').write_text(json.dumps(summary,indent=2)+'\n')
    (args.out/'meta.json').write_text(json.dumps(meta,indent=2)+'\n')
if __name__=='__main__':main()
