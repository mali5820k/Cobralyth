# SPDX-FileCopyrightText: 2022 Muhammad H. Ali (mali5820k)
# SPDX-License-Identifier: MIT
"""Build equivalent sequential and permuted workloads and the native controls."""
import sys
import os
from build import ROOT,WORK,BASE,run,pinned
from table import replace
sys.path.insert(0,str(ROOT/'experimental/table-study'))
from family_profile import profile

STUDY=ROOT/'experimental/table-study'
CORPUS=ROOT/'.build/storage-proof'
def prepare(lanes):
    os.environ.update(TMPDIR=str(WORK/"tmp"),ZIG_GLOBAL_CACHE_DIR=str(ROOT/".build/clythc/zig-global"),ZIG_LOCAL_CACHE_DIR=str(ROOT/".build/clythc/zig-local"))
    CORPUS.mkdir(parents=True,exist_ok=True)
    for name in ('families.clyth','source-index.input','expected-index'):
        f=CORPUS/name
        if f.exists():
            if f.read_bytes()!=pinned(name):raise ValueError('existing corpus differs: '+name)
        else:f.write_bytes(pinned(name))
    from run import inputs,digest
    keys=CORPUS/'storage-projection-confirm-20261128'
    if not (keys/'same-low16-16384/keys.bin').exists():
        keys.mkdir(parents=True,exist_ok=True);inputs(keys,True)
    boost=ROOT/'.build/http-portfolio/deps/usr/include'
    if digest(boost/'boost/unordered/detail/foa/core.hpp')!='b7cbe1da71b8879658945233faaca48935d45d07be5925f77aefe19d297b76da':raise ValueError('Boost headers differ from the pinned control')
    record=ROOT/'benchmarks/clyth/matched/record-large.clyth'
    permuted=WORK/'permuted.clyth'
    permuted.write_text(replace(record.read_text(),'Key value=cloned.get(cast<int64>(i));','int32 idx=cast<int32>(bit_and(cast<int64>(i)*40503,cast<int64>(n-1))); Key value=cloned.get(cast<int64>(idx));').replace('value.id==cast<int64>(i)','value.id==cast<int64>(idx)'))
    cpp=WORK/'permuted.cpp'
    cpp.write_text(replace((STUDY/'application.cpp').read_text(),'Key value=clone.at(i); hits+=value.id==i','int idx=(int64_t(i)*40503)&(n-1); Key value=clone.at(idx); hits+=value.id==idx'))
    for lane in lanes:
        if lane in ('std','boost'):
            for name,src in [('records',STUDY/'application.cpp'),('permuted',cpp),('scalar',STUDY/'native.cpp')]:
                run('g++','-O2','-DNDEBUG','-std=c++20','-I',boost,'-DPROVIDER='+str(int(lane=='boost')),src,'-o',WORK/(lane+'-'+name))
            continue
        sdk=BASE if lane=='public' else WORK/(lane+'-sdk')
        for name,src in [('records',record),('permuted',permuted),('scalar',STUDY/'workload.clyth'),('app',CORPUS/'families.clyth')]:
            dest=WORK/(lane+'-'+name);ir=dest.with_suffix('.ll')
            run(sdk/'bin/clythc','build',src,'--emit-llvm',ir,'-o',dest)
            run(sdk/'libexec/zig-c.sh','-S','-g0',ir,'-o',dest.with_suffix('.s'))
            run(sdk/'libexec/zig-c.sh','-S','-emit-llvm','-g0',ir,'-o',dest.with_suffix('.opt.ll'))
        if lane=='fusion':profile(sdk,WORK/'fusion-app.ll',CORPUS,WORK/'fusion-counts')
if __name__=='__main__':prepare(sys.argv[1:])
