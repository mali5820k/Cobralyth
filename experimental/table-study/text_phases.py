# SPDX-FileCopyrightText: 2022 Muhammad H. Ali (mali5820k)
# SPDX-License-Identifier: MIT
"""Compare the established counted-string table phases with the two native API clients."""
import argparse
import json
import os
import random
import subprocess
from pathlib import Path

from build import HERE, ROOT, SDK, WORK
from run import digest

N = 16384
NATIVE = r'''
#define main portfolio_main
#include "application.cpp"
#undef main
int main() {
    constexpr int n=16384;
    std::vector<std::string> words;
    words.reserve(n);
    for (unsigned i=0; i<n; ++i) {
        constexpr char pattern[]="field:xx\0dynamic";
        std::string w(pattern,sizeof(pattern)-1);
        unsigned k=(i*40503U)&(n-1);
        w[6]=static_cast<char>(k&255U);
        w[7]=static_cast<char>(k>>8);
        words.push_back(std::move(w));
    }
    Map<std::string,int64_t> fields;
    fields.reserve(n);
    auto t=Clock::now();
    for(int i=0;i<n;++i) fields.insert_or_assign(words[i],i);
    report("textmap.insert",t,n,fields.size());
    t=Clock::now(); fields.reserve(n*3); report("textmap.rehash",t,n,fields.size());
    int check=0; t=Clock::now(); for(auto const& w:words) check+=fields.at(w);
    report("textmap.lookup",t,n,check);
    check=0; t=Clock::now(); for(auto const& w:words) check+=fields.erase(w);
    report("textmap.erase",t,n,check);
    Set<std::string,std::hash<std::string>> keys; keys.reserve(n);
    t=Clock::now(); for(auto const& w:words) keys.insert(w);
    report("textset.insert",t,n,keys.size());
    t=Clock::now(); keys.reserve(n*3); report("textset.rehash",t,n,keys.size());
    check=0; t=Clock::now(); for(auto const& w:words) check+=keys.count(w);
    report("textset.lookup",t,n,check);
    check=0; t=Clock::now(); for(auto const& w:words) check+=keys.erase(w);
    report("textset.erase",t,n,check);
}
'''


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('output',type=Path)
    parser.add_argument('--cpu',type=int,default=2)
    parser.add_argument('--seed',type=int,default=6391)
    parser.add_argument('--blocks',type=int,default=13)
    parser.add_argument('--boost',type=Path,default=ROOT/'.build/http-portfolio/deps/usr/include')
    args=parser.parse_args()
    if args.output.exists(): parser.error('choose a fresh output path')
    if args.blocks<2: parser.error('at least two measured blocks are required')
    if digest(args.boost/'boost/unordered/detail/foa/core.hpp')!='b7cbe1da71b8879658945233faaca48935d45d07be5925f77aefe19d297b76da':
        parser.error('expected the pinned Boost.Unordered headers')
    os.sched_setaffinity(0,{args.cpu})
    directory=WORK/'string-phases'
    directory.mkdir(parents=True,exist_ok=True)
    source=(ROOT/'benchmarks/clyth/matched/workload.clyth').read_text()
    text=source[:source.index('int64 sumElement')]+source[source.index('void benchTextTables()'):source.index('// Grow a single binary string')]
    app=directory/'text.clyth'
    app.write_text(text+'\nint32 main() { benchTextTables(); return 0; }\n')
    native=directory/'text.cpp'
    native.write_text(NATIVE)
    compilers={'cc':SDK/'bin/clythc','grouped':ROOT/'dist/clythc'}
    lanes=list(compilers)+['libstdcxx','boost']
    for lane,cli in compilers.items():
        subprocess.run([cli,'build',app,'-o',directory/lane],check=True)
    for provider,lane in enumerate(lanes[2:]):
        subprocess.run(['g++','-O2','-std=c++20',f'-DPROVIDER={provider}','-I',args.boost,'-I',HERE,native,'-o',directory/lane],check=True)
    measures=[]
    rng=random.Random(args.seed)
    phases={f'text{collection}.{op}' for collection in ('map','set') for op in ('insert','rehash','lookup','erase')}
    for block in range(args.blocks+1):
        rng.shuffle(lanes)
        for lane in lanes:
            values={}
            for line in subprocess.check_output([directory/lane],text=True).splitlines():
                op,ns,n,check=line.split()
                expected=N*(N-1)//2 if op=='textmap.lookup' else N
                if op in values or int(n)!=N or int(check)!=expected or int(ns)<=0: raise ValueError(line)
                values[op]=int(ns)
            if set(values)!=phases: raise ValueError((lane,values))
            measures.append(dict(block=block,lane=lane,ns=values))
    receipt=dict(keys=N,bytesPerKey=16,embeddedNul=True,blocks=args.blocks,warmupBlock=0,seed=args.seed,cpu=args.cpu,
                 binaries={k:digest(directory/k) for k in lanes},sources={p.name:digest(p) for p in (app,native,HERE/'application.cpp')},
                 sdks={lane:cli.resolve().parents[1].name for lane,cli in compilers.items()},records=measures)
    with args.output.open('x') as f:json.dump(receipt,f,separators=(',',':'));f.write('\n')


if __name__=='__main__':
    main()
