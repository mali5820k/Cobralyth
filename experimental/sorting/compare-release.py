# SPDX-FileCopyrightText: 2022 Muhammad H. Ali (mali5820k)
# SPDX-License-Identifier: MIT
"""Interleave two sealed SDKs through their unchanged public sorting calls."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import random
import statistics
import subprocess
from measure import AREA, ROOT, KINDS, SHAPES, corpus, words

def sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()

def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('baseline',type=Path)
    ap.add_argument('candidate',type=Path)
    ap.add_argument('out',type=Path)
    res=ap.parse_args()
    out=res.out.resolve()
    out.mkdir(parents=True,exist_ok=False)
    cpu=min(os.sched_getaffinity(0))
    os.sched_setaffinity(0,{cpu})
    src=ROOT/'experimental/sorting'
    setup=(src/'radix.clyth').read_text().split('int32 main()')[0]
    driver=(src/'ports-main.clyth').read_text()
    start=driver.index('void runKernel')
    end=driver.index('void verifyPermutation')
    driver=driver[:start]+'''array<int32> makeOrder<C,P>(view<C> ctx,view<P> pred,int32 mode,int32 n) {
        return stableSortOrder<C,P>(ctx,pred);
    }
'''+driver[end:]
    lo=driver.index('            if (cfg[2]==5)')
    driver=driver[:lo]+'            sortInt32<array<int32>>(a);\n'+driver[driver.index('            elapsed',lo):]
    test=out/'sort.clyth'
    test.write_text(setup+driver)
    identities={}
    env=os.environ.copy()
    (out/'tmp').mkdir()
    env['TMPDIR']=str(out/'tmp')
    for k,cli in [('old',res.baseline),('new',res.candidate)]:
        cli=cli.resolve(strict=True)
        subprocess.run([cli,'build',test,'--emit-llvm',out/(k+'.ll'),'-o',out/k],env=env,check=True)
        identities[k]=dict(compiler=str(cli),frontend=sha(cli.parents[1]/'libexec/frontend'),executable=sha(out/k),llvm=sha(out/(k+'.ll')))
    with (out/'raw.jsonl').open('x') as raw:
        for seed in (173,541):
            rng=random.Random(seed)
            for n in (1024,16384):
                for shape in SHAPES:
                    data=corpus(n,shape,seed)
                    (out/'keys.bin').write_bytes(words(data))
                    (out/'expected.bin').write_bytes(words(sorted(data)))
                    for k,kind in enumerate(KINDS):
                        (out/'config.bin').write_bytes(words([5,k,3]))
                        for block in range(6):
                            lanes=['old','new']
                            if block%2==0:ascending=rng.randrange(2)
                            if (ascending+block)%2:lanes.reverse()
                            row={}
                            for lane in lanes:
                                xs=list(map(int,subprocess.check_output([out/lane],cwd=out,text=True).split()))
                                if len(xs)!=5 or min(xs)<0: raise ValueError(xs)
                                row[lane]=xs
                            raw.write(json.dumps(dict(seed=seed,n=n,shape=shape,kind=kind,block=block,order=lanes,samples=row))+'\n')
                        raw.flush()
    (out/'manifest.json').write_text(json.dumps(dict(identities=identities,source=sha(test),cpu=cpu,warmup=1,blocks=6,visits=5,
        compiler_options='SDK release defaults',raw_sha256=sha(out/'raw.jsonl')),indent=2)+'\n')

if __name__=='__main__':main()
