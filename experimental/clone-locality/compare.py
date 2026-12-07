# SPDX-FileCopyrightText: 2022 Muhammad H. Ali (mali5820k)
# SPDX-License-Identifier: MIT
"""Compare the actual native storage architectures and isolated Clyth SDKs."""
import argparse
import hashlib
import json
import os
import platform
import random
import resource
import statistics
import struct
import subprocess
from pathlib import Path
from candidates import HERE, ROOT, SDK, WORK, run

PROVIDERS=('std','boost-flat','boost-node','ankerl','segmented','emilib2','emhash8','absl','emilib2-mix','emhash8-mix')
CASES=('sequential','stride256','random64','upper32','shuffled','mixed-growth')
OUT=ROOT/'benchmarks/results/experiments/clone-locality-2026-11-29'
REF=ROOT/'experimental/probe-reuse'
N=262144
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()

def inputs():
    for case in CASES:
        n=N if case=='sequential' else 65536
        rng=random.Random(5192831)
        if case in ('random64','mixed-growth'):keys=[rng.getrandbits(64) for _ in range(n)]
        elif case=='stride256':keys=[i*256 for i in range(n)]
        elif case=='upper32':keys=[(i<<32)|0x80000000000000a0 for i in range(n)]
        else:
            keys=list(range(n))
            if case=='shuffled':rng.shuffle(keys)
        assert len(set(keys))==n
        d=WORK/case;d.mkdir(exist_ok=True,parents=True)
        (d/'keys64.bin').write_bytes(struct.pack('<'+'Q'*n,*keys))

def prepare(lanes):
    inputs()
    boost=ROOT/'.build/http-portfolio/deps/usr/include'
    ankerl=ROOT/'.build/table-study/upstream'
    for path,expected in [(boost/'boost/unordered/detail/foa/core.hpp','b7cbe1da71b8879658945233faaca48935d45d07be5925f77aefe19d297b76da'),(ankerl/'unordered_dense.h','bc1174255ec5052ec6b82d69fb8e58b4d29615306996241df33f2c4cc47465a1'),(ankerl/'stl.h','954c0d08b6e14cc328dd1fdd359333f91a26546e6062c8b03c0b04056296e786')]:
        if sha(path)!=expected:raise ValueError(path)
    for lane in lanes:
        for mixed in (False,True):
            native=lane in PROVIDERS
            suffix='cpp' if native else 'clyth'
            code=(REF/('managed-distribution.'+suffix)).read_text()
            if native:
                a=code.index('#if PROVIDER');b=code.index('#endif',a)
                code=code[:a]+'#include "providers.hpp"'+code[b+6:]
            if mixed:
                # Keep distinct text, short and long spill lengths, and the
                # checksum equivalent in both languages. Include growth.
                if native:
                    code=code.replace('m.reserve(n);','').replace('item.id=i;m.insert_or_assign','item.id=i;item.bytes.assign(13+(i%7)*(i%7)*4,static_cast<char>(65+(i%25)));item.bytes[12]=0;m.insert_or_assign')
                    code=code.replace('v.bytes[12]==0','v.bytes[12]==0 && v.bytes.size()==static_cast<size_t>(13+(v.id%7)*(v.id%7)*4) && v.bytes[0]==65+(v.id%25)')
                else:
                    code=code.replace('m.reserve(n);','').replace('item.id=cast<int64>(i); m.putCopy','item.id=cast<int64>(i); item.bytes="r".repeat(cast<int64>(13+(i%7)*(i%7)*4)); item.bytes[0]=cast<char>(65+i%25); item.bytes[12]=0; m.putCopy')
                    # All bytes other than the mutated first byte stay equal too.
                    code=code.replace('value.bytes[12]==0','value.bytes[12]==0 && value.bytes.length()==13+(value.id%7)*(value.id%7)*4 && value.bytes[0]==cast<char>(65+value.id%25)')
                    code=code.replace('value.bytes.length()','value.bytes.length')
                if native:code=code.replace('static_cast<char>(65+(i%25)));item.bytes[12]=0;',"'r');item.bytes[0]=static_cast<char>(65+(i%25));item.bytes[12]=0;")
            if lane in ('emhash8','emhash8-mix'):
                # This revision exposes only the rvalue insert_or_assign overload.
                # A copy of the lvalue is required; retain it inside the timed operation.
                code=code.replace('insert_or_assign(keys[i],item)','insert_or_assign(keys[i],Item(item))')
            name=lane+('-mixed' if mixed else '-fixed')
            src=WORK/(name+'.'+suffix);src.write_text(code);exe=WORK/name
            if native:
                if lane=='absl':
                    absl=WORK/'abseil-cpp-255c84dadd029fd8ad25c5efb5933e47beaa00c7'
                    project=WORK/'absl-project';project.mkdir(exist_ok=True)
                    (project/'CMakeLists.txt').write_text(f"""cmake_minimum_required(VERSION 3.16)
project(clyth_controls LANGUAGES CXX)
set(CMAKE_CXX_STANDARD 20)
add_subdirectory("{absl}" absl-build EXCLUDE_FROM_ALL)
foreach(op fixed mixed scalar legacy legacyperm)
if(EXISTS "{WORK}/absl-${{op}}.cpp")
add_executable(absl-${{op}} "{WORK}/absl-${{op}}.cpp")
target_include_directories(absl-${{op}} PRIVATE "{HERE}")
target_compile_definitions(absl-${{op}} PRIVATE PROVIDER=7)
target_link_libraries(absl-${{op}} PRIVATE absl::flat_hash_map absl::flat_hash_set)
endif()
endforeach()
""")
                    run('cmake','-S',project,'-B',project/'obj','-G','Ninja','-DCMAKE_BUILD_TYPE=Release','-DCMAKE_CXX_FLAGS_RELEASE=-O2 -DNDEBUG','-DCMAKE_RUNTIME_OUTPUT_DIRECTORY='+str(WORK))
                    run('cmake','--build',project/'obj','-j4','--target',name)
                else:
                    em=WORK/'emhash-e7c21567a8b28130c9ba290829f4220a50337877/include'
                    run('g++','-O2','-DNDEBUG','-std=c++20','-DPROVIDER='+str(PROVIDERS.index(lane)),'-I',HERE,'-I',boost,'-I',ankerl,'-I',em,src,'-o',exe)
            else:
                sdk=SDK if lane=='production' else WORK/(lane+'-sdk')
                run(sdk/'bin/clythc','build',src,'--emit-llvm',exe.with_suffix('.ll'),'-o',exe)
                run(sdk/'libexec/audit_no_gnu_abi.sh',exe,stdout=subprocess.DEVNULL)
            run(exe,cwd=WORK/'stride256',stdout=subprocess.DEVNULL)

def measure(lanes,name,blocks,seed,reuse_screen=False):
    OUT.mkdir(exist_ok=True,parents=True)
    dest=OUT/(name+'.json')
    if dest.exists():raise FileExistsError(dest)
    os.sched_setaffinity(0,{2})
    rng=random.Random(seed); jobs=[(lane,case) for lane in lanes for case in CASES];rows=[]
    programs={};sources={};failed={}
    prior={}
    if reuse_screen:
        path=OUT/'native-additions.json'
        screen=json.loads(path.read_text())
        for lane in ('emhash8','emilib2'):
            case='upper32'
            exe=WORK/(lane+'-fixed')
            assert screen['executables'][exe.name]==sha(exe) and screen['inputs'][case]==sha(WORK/case/'keys64.bin')
            assert any(r['lane']==lane and r['case']==case for r in screen['samples']+screen['failed'])
            prior[lane,case]=dict(lane=lane,case=case,receipt=path.name,sha256=sha(path))
    resource.setrlimit(resource.RLIMIT_CORE,(0,0))
    for block in range(blocks+1):
        rng.shuffle(jobs)
        for lane,case in jobs:
            exe=WORK/(lane+('-mixed' if case=='mixed-growth' else '-fixed'))
            if (lane,case) in failed or (lane,case) in prior:continue
            with (WORK/'stdout').open('w+b') as output,(WORK/'stderr').open('w+b') as err:
                proc=subprocess.Popen([exe],cwd=WORK/case,stdout=output,stderr=err);_,status,usage=os.wait4(proc.pid,0)
                proc.returncode=os.waitstatus_to_exitcode(status)
                if proc.returncode:
                    err.seek(0);output.seek(0)
                    failed[lane,case]=dict(lane=lane,case=case,block=block,exit=proc.returncode,stderr=err.read().decode(errors='replace'),stdout=output.read().decode(errors='replace'),elf=sha(exe))
                    continue
                output.seek(0);ph={}
                n=N if case=='sequential' else 65536
                for line in output.read().decode().splitlines():
                    k,ns,count,verified=line.split()
                    if int(count)!=int(verified) or int(count)!=n-(k=='erase') or int(ns)<=0:raise ValueError(line)
                    ph[k]=int(ns)/int(count)
                if set(ph)!={'insert','copy','sequence','permutation','replace','erase'}:raise ValueError(ph)
            rows.append(dict(block=block,lane=lane,case=case,nsPerOp=ph,peakKiB=usage.ru_maxrss))
            if block==0:
                programs[exe.name]=sha(exe);sources[exe.name]=sha(exe.with_suffix('.cpp' if lane in PROVIDERS else '.clyth'))
        print(name,block,flush=True)
    with dest.open('x') as f:
        json.dump(dict(cpu=2,seed=seed,blocks=blocks,warmupBlock=0,compiler=SDK.name,host=platform.uname()._asdict(),cxx=subprocess.check_output(['g++','--version'],text=True).splitlines()[0],cxxflags=['-O2','-DNDEBUG','-std=c++20'],inputs={case:sha(WORK/case/'keys64.bin') for case in CASES},sources=sources,executables=programs,failed=list(failed.values()),priorMeasurements=list(prior.values()),samples=rows),f,separators=(',',':'));f.write('\n')
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('action',choices=('prepare','measure'));p.add_argument('lanes',nargs='+')
    p.add_argument('--id');p.add_argument('--blocks',type=int,default=9);p.add_argument('--seed',type=int,default=14751)
    p.add_argument('--reuse-pathology-screen',action='store_true')
    a=p.parse_args()
    if a.action=='prepare':prepare(a.lanes)
    else:measure(a.lanes,a.id,a.blocks,a.seed,a.reuse_pathology_screen)
