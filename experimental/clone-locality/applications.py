# SPDX-FileCopyrightText: 2022 Muhammad H. Ali (mali5820k)
# SPDX-License-Identifier: MIT
"""Check the existing identifier concordance and scalar traversal across native controls."""
import json
import os
import random
import subprocess
import time
from compare import HERE, OUT, PROVIDERS, ROOT, SDK, WORK, run, sha
from candidates import old

def main():
    corpus=ROOT/'.build/storage-proof'
    corpus.mkdir(exist_ok=True)
    for name in ('families.clyth','source-index.input','expected-index'):
        content=old.pinned(name)
        if not (corpus/name).exists():(corpus/name).write_bytes(content)
        if (corpus/name).read_bytes()!=content:raise ValueError(name)
    ids=('production','direct','partitioned',*PROVIDERS[:8])
    commands={}
    for lane in ids:
        if lane not in PROVIDERS:
            sdk=SDK if lane=='production' else WORK/(lane+'-sdk')
            for op,src in [('families',corpus/'families.clyth'),('iteration',ROOT/'experimental/table-study/traverse.clyth')]:
                exe=WORK/(lane+'-'+op)
                run(sdk/'bin/clythc','build',src,'--emit-llvm',exe.with_suffix('.ll'),'-o',exe)
                commands[lane,op]=[exe]
        else:
            code=(ROOT/'experimental/table-study/application.cpp').read_text()
            a=code.index('#if PROVIDER');b=code.index('bool wordStart')
            code=code[:a]+'#include "providers.hpp"\n'+code[b:]
            if lane=='emhash8':code=code.replace('map.insert_or_assign(key.id,key)','map.insert_or_assign(key.id,Key(key))')
            # Sample the clock before output, like the Clyth traversal.
            code=code.replace("std::cout<<op<<' '<<std::chrono::duration_cast<std::chrono::nanoseconds>(Clock::now()-start).count()","auto elapsed=std::chrono::duration_cast<std::chrono::nanoseconds>(Clock::now()-start).count(); std::cout<<op<<' '<<elapsed")
            src=WORK/(lane+'-application.cpp');src.write_text(code);exe=src.with_suffix('')
            if lane=='absl':
                project=WORK/'absl-project'
                projectfile=project/'CMakeLists.txt'; cm=projectfile.read_text()
                if 'scalar legacy legacyperm application)' not in cm:
                    projectfile.write_text(cm.replace('scalar legacy legacyperm)','scalar legacy legacyperm application)'))
                run('cmake','-S',project,'-B',project/'obj',stdout=subprocess.DEVNULL)
                run('cmake','--build',project/'obj','-j4','--target',exe.name,stdout=subprocess.DEVNULL)
            else:
                run('g++','-O2','-DNDEBUG','-std=c++20','-DPROVIDER='+str(PROVIDERS.index(lane)),
                    '-I',HERE,'-I',ROOT/'.build/http-portfolio/deps/usr/include','-I',ROOT/'.build/table-study/upstream',
                    '-I',WORK/'emhash-e7c21567a8b28130c9ba290829f4220a50337877/include',src,'-o',exe)
            for op in ('families','iteration'):commands[lane,op]=[exe,op]
    results=OUT/'applications.json'
    if results.exists():raise FileExistsError(results)
    jobs=list(commands);rows=[]
    rng=random.Random(194782);os.sched_setaffinity(0,{2})
    oracle=(corpus/'expected-index').read_bytes()
    for block in range(12):
        rng.shuffle(jobs)
        for lane,op in jobs:
            start=time.perf_counter_ns()
            p=subprocess.run(commands[lane,op],cwd=corpus,capture_output=True,check=True)
            elapsed=time.perf_counter_ns()-start
            if op=='families':
                assert p.stdout==oracle
                ns={'program-including-output':elapsed}
            else:
                ns={}
                for line in p.stdout.splitlines():
                    name,t,n,checksum=line.split()
                    assert int(n)==int(checksum)==65536 and int(t)>0
                    ns[name.decode()]=int(t)/int(n)
                assert len(ns)==2
            rows.append(dict(block=block,case=op,lane=lane,nsPerOp=ns))
    results.write_text(json.dumps(dict(cpu=2,blocks=11,warmupBlock=0,seed=194782,oracle=sha(corpus/'expected-index'),
        input=sha(corpus/'source-index.input'),executables={l+'/'+op:sha(cmd[0]) for (l,op),cmd in commands.items()},samples=rows),separators=(',',':'))+'\n')

if __name__=='__main__': main()
