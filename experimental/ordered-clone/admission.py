# SPDX-FileCopyrightText: 2022 Muhammad H. Ali (mali5820k)
# SPDX-License-Identifier: MIT
"""Count the start, allocation and full-key commit edges without changing any timed binary."""
import argparse
import json
import re
from pathlib import Path
from measure import HERE, WORK, SDK, run, sha

def trace(lane,dest):
    sdk=WORK/(lane+'-sdk')
    app=WORK/(lane+'-admission');ir=app.with_suffix('.ll')
    run(sdk/'bin/clythc','build',HERE/'selection.clyth','--emit-llvm',ir,'-o',app)
    source=ir.read_text()
    pattern=r'^define internal \{i1,i1\} @k\.result\.intrinsic_Buckets[^\n]*?\.stageDenseCopy\([^\n]*\).*?^}'
    def inject(m):
        body=m[0];idx=body.index('entry:\n')+len('entry:\n')
        body=body[:idx]+'  call void @observe_admission(i32 0)\n'+body[idx:]
        for phase,op in [(1,'allocateBlocks'),(2,'acquireDenseChildren')]:
            pattern=r'(^  [^\n]*call [^\n]*?\.'+op+r'\([^\n]*)'
            body,count=re.subn(pattern,'  call void @observe_admission(i32 '+str(phase)+')\n'+r'\1',body,flags=re.M)
            assert count==1,(op,count)
        return body
    modified,count=re.subn(pattern,inject,source,flags=re.M|re.S);assert count==1
    traceir=WORK/(lane+'-diagnostic-admission.ll');traceir.write_text(modified+'\ndeclare void @observe_admission(i32)\n')
    c=app.with_suffix('.c')
    c.write_text('#include <stdio.h>\nstatic unsigned counts[3]; void observe_admission(int n){++counts[n];}\n__attribute__((destructor)) static void report(void){fprintf(stderr,"%u %u %u\\n",counts[0],counts[1],counts[2]);}\n')
    exe=WORK/(lane+'-admission-trace')
    run(sdk/'libexec/zig-c.sh',traceir,c,*(sdk/'lib'/n for n in ['platform.o','standard.o','allocator.o']),'-g0','-Wl,--gc-sections','-o',exe)
    result=list(map(int,run(exe,capture_output=True,text=True).stderr.split()))
    assert result==[2,2,1],result
    with dest.open('x') as f:json.dump(dict(source=sha(HERE/'selection.clyth'),tracedIR=sha(traceir),attempted=result[0],allocated=result[1],certified=result[2],exit=0),f,indent=2)
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('lane');p.add_argument('receipt',type=Path);a=p.parse_args();trace(a.lane,a.receipt)
