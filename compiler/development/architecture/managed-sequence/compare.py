#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 Muhammad H. Ali
# SPDX-License-Identifier: MIT
"""Compare an ordinary struct wrapper with built-in Vector using one Position workload."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import random
import re
import statistics
import subprocess

HERE = Path(__file__).resolve().parent
ARCH = HERE.parent


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--sdk', required=True, type=Path)
    parser.add_argument('--work', required=True, type=Path, help='new directory')
    parser.add_argument('--cpu', type=int, default=min(os.sched_getaffinity(0)))
    parser.add_argument('--trials', type=int, default=9)
    args = parser.parse_args()
    if args.trials < 3 or args.cpu not in os.sched_getaffinity(0):
        parser.error('specify at least three trials and an available CPU')
    sdk = args.sdk.resolve(strict=True)
    work = args.work.resolve()
    work.mkdir(parents=True)
    compiler = sdk/'bin/clythc'
    cc = sdk/'libexec/zig-c.sh'
    lib = sdk/'lib'
    caches = ARCH.parents[2]/'.build/architecture'
    env = os.environ | {'TMPDIR':str(work),'ZIG_GLOBAL_CACHE_DIR':str(caches/'zig-global'),
                        'ZIG_LOCAL_CACHE_DIR':str(caches/'zig-local'), 'CLYTH_PRODUCTION_LTO':'off',
                        'CLYTH_ZIG_TARGET':os.uname().machine+'-linux-musl'}
    commands = []
    def run(*args, result=False):
        command = list(map(str,args))
        commands.append(command)
        return subprocess.run(command,cwd=work,env=env,capture_output=result,text=True,check=True)
    original = (ARCH/'position-batch.clyth').read_text()
    adapted = original.replace('Vector<Position>','Sequence<Position>').replace('positions[index]','positions.at(index)')
    # Both modules use the same active optimizer and toolchain. Only the
    # descriptor type and its read syntax differ in the workload itself.
    variants = {'builtin':original,'sequence':(HERE/'sequence.clyth').read_text()+'\n'+adapted}
    run(cc,'-c','-DCLYTH_POSITION_OWNED',ARCH/'position-batch.c','-o','harness.o')
    evidence={}
    for name, source in variants.items():
        (work/(name+'.clyth')).write_text(source)
        run(compiler,'emit-llvm',name+'.clyth','-o',name+'.ll')
        raw=(work/(name+'.ll')).read_text()
        entry='  %code = call i32 @f.main()'
        assert raw.count(entry)==1
        (work/(name+'.entry.ll')).write_text(raw.replace(entry,entry.replace('@f.main','@positionBenchRun'))+
                                             '\ndeclare i32 @positionBenchRun()\n')
        run(cc,'-g0','-s','-Wno-override-module','-Wl,--gc-sections',name+'.entry.ll',lib/'platform.o',
            lib/'standard.o','harness.o',lib/'allocator.o','-o',name)
        run(cc,'-Wno-override-module','-S','-emit-llvm',name+'.ll','-o',name+'.opt.ll')
        run(cc,'-Wno-override-module','-S',name+'.ll','-o',name+'.s')
        ir=(work/(name+'.opt.ll')).read_text()
        exported=re.search(r'^define[^\n]* @f\.positionBatch\([^\n]*\n.*?^}',ir,re.M|re.S)
        assert exported, name
        (work/(name+'.batch.opt.ll')).write_text(exported[0]+'\n')
        evidence[name]={'sourceSha256':hashlib.sha256(source.encode()).hexdigest(),
                        'binarySha256':hashlib.sha256((work/name).read_bytes()).hexdigest(),
                        'exportedBatchCallSites':re.findall(r'\bcall [^\n@]*@([^ (]+)',exported[0])}
    counts=[16,256,1024]
    cases=[(n,k) for _ in range(args.trials) for n in counts for k in variants]
    random.Random(19021).shuffle(cases)
    raw=[]
    for n,name in cases:
        rounds=max(256,524288//n)
        result=run('taskset','-c',str(args.cpu),'env','POSITION_COUNT='+str(n),'POSITION_ROUNDS='+str(rounds),
                   'POSITION_ESTIMATE=0','POSITION_REUSE=0','POSITION_LATENCY=0','POSITION_PEER=0',
                   work/name,result=True)
        row=json.loads(result.stdout)
        raw.append({'type':name,'size':n,**row})
    stats={}
    for n in counts:
        observed=[r for r in raw if r['size']==n]
        assert len({r['checksum'] for r in observed})==1
        for name in variants:
            samples=[r['elapsedNs']/r['rounds'] for r in observed if r['type']==name]
            q=statistics.quantiles(samples,method='inclusive')
            stats[str(n)+'/'+name]={'medianNsPerBatch':statistics.median(samples),'q1':q[0],'q3':q[2]}
    (work/'comparison.json').write_text(json.dumps(dict(cpu=args.cpu,trials=args.trials,raw=raw,summary=stats,
                                                        variants=evidence,commands=commands),indent=2)+'\n')
    print(json.dumps(stats,indent=2))

if __name__=='__main__':
    main()
