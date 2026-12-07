# SPDX-FileCopyrightText: 2022 Muhammad H. Ali (mali5820k)
# SPDX-License-Identifier: MIT
"""Replay the specific 262144-record benchmark in the preceding qualification."""
import argparse
import json
import os
import random
import resource
import subprocess
from compare import PROVIDERS, HERE, REF, ROOT, SDK, WORK, OUT, run, sha

PHASES={'insert','copy','mixed','remove','map_insert','map_copy','map_get_copy'}
def prepare(lanes):
    for lane in lanes:
        for perm in (False,True):
            name=lane+('-legacyperm' if perm else '-legacy');exe=WORK/name
            if lane in PROVIDERS:
                s=(ROOT/'experimental/table-study/application.cpp').read_text()
                a=s.index('#if PROVIDER');b=s.index('struct Key {')
                s=s[:a]+'#include "providers.hpp"\n'+s[b:s.index('int iteration()')]+'int main(){return records();}\n'
                # Sample before any output, as in the Clyth reference.
                s=s.replace("std::cout<<op<<' '<<std::chrono::duration_cast<std::chrono::nanoseconds>(Clock::now()-start).count()", "auto ns=std::chrono::duration_cast<std::chrono::nanoseconds>(Clock::now()-start).count(); std::cout<<op<<' '<<ns")
                if perm:s=s.replace('Key value=clone.at(i); hits+=value.id==i','int idx=(int64_t(i)*40503)&(n-1);Key value=clone.at(idx); hits+=value.id==idx')
                if lane in ('emhash8','emhash8-mix'):s=s.replace('map.insert_or_assign(key.id,key)','map.insert_or_assign(key.id,Key(key))')
                src=exe.with_suffix('.cpp');src.write_text(s)
                if lane=='absl':
                    project=WORK/'absl-project'
                    run('cmake','-S',project,'-B',project/'obj')
                    run('cmake','--build',project/'obj','-j4','--target',name)
                else:
                    run('g++','-O2','-DNDEBUG','-std=c++20','-DPROVIDER='+str(PROVIDERS.index(lane)),'-I',HERE,'-I',ROOT/'.build/table-study/upstream','-I',ROOT/'.build/http-portfolio/deps/usr/include','-I',WORK/'emhash-e7c21567a8b28130c9ba290829f4220a50337877/include',src,'-o',exe)
            else:
                s=(ROOT/'benchmarks/clyth/matched/record-large.clyth').read_text()
                if perm:s=s.replace('Key value=cloned.get(cast<int64>(i));','int32 idx=cast<int32>(bit_and(cast<int64>(i)*40503,cast<int64>(n-1))); Key value=cloned.get(cast<int64>(idx));').replace('value.id==cast<int64>(i)','value.id==cast<int64>(idx)')
                src=exe.with_suffix('.clyth');src.write_text(s)
                sdk=SDK if lane=='production' else WORK/(lane+'-sdk')
                run(sdk/'bin/clythc','build',src,'--emit-llvm',exe.with_suffix('.ll'),'-o',exe)
def measure(lanes,id,seed,blocks):
    dest=OUT/(id+'.json')
    if dest.exists():raise FileExistsError(dest)
    os.sched_setaffinity(0,{2});rng=random.Random(seed);rows=[];failed={}
    resource.setrlimit(resource.RLIMIT_CORE,(0,0))
    jobs=[(l,c) for l in lanes for c in ('legacy','legacyperm')]
    for block in range(blocks+1):
        rng.shuffle(jobs)
        for lane,c in jobs:
            if (lane,c) in failed:continue
            exe=WORK/(lane+'-'+c)
            with (WORK/'legacy.stdout').open('w+b') as out,(WORK/'legacy.stderr').open('w+b') as err:
                p=subprocess.Popen([exe],stdout=out,stderr=err,cwd=WORK);_,status,usage=os.wait4(p.pid,0);p.returncode=os.waitstatus_to_exitcode(status)
                if p.returncode:
                    err.seek(0);failed[lane,c]=dict(lane=lane,case=c,exit=p.returncode,stderr=err.read().decode(errors='replace'));continue
                out.seek(0);ph={}
                for line in out.read().splitlines():
                    op,ns,n,check=line.split();k=op.decode()
                    assert int(ns)>0 and int(check)==262144 and int(n)==262144*(2 if k=='mixed' else 1)
                    ph[k]=int(ns)/int(n)
                assert set(ph)==PHASES
            rows.append(dict(lane=lane,case=c,block=block,nsPerOp=ph,peakKiB=usage.ru_maxrss))
        print(id,block,flush=True)
    with dest.open('x') as out:json.dump(dict(cpu=2,blocks=blocks,seed=seed,warmupBlock=0,executables={l+'-'+c:sha(WORK/(l+'-'+c)) for l,c in jobs},samples=rows,failed=list(failed.values())),out,separators=(',',':'))
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('action');p.add_argument('lanes',nargs='+');p.add_argument('--id');p.add_argument('--blocks',type=int,default=9);p.add_argument('--seed',type=int,default=39751);a=p.parse_args()
    if a.action=='prepare':prepare(a.lanes)
    else:measure(a.lanes,a.id,a.seed,a.blocks)
