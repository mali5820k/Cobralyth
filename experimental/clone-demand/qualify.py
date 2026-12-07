# SPDX-FileCopyrightText: 2022 Muhammad H. Ali (mali5820k)
# SPDX-License-Identifier: MIT
"""Verify release-candidate apps against timed binaries, ownership audits and negative fixtures."""
from pathlib import Path
import argparse
import gzip
import json
import os
import re
import shutil
import subprocess
import sys
from panel import AREA, OUT, ROOT, SDK, WORK, HERE, sdk, digest, run
LANE='demand-production'

def prepare():
    candidate=WORK/(LANE+'-sdk')
    for part in ('bin','libexec','lib'):
        shutil.copytree(SDK/part,candidate/part,dirs_exist_ok=True)
    for name in ('ExternalLicenses.json','THIRD_PARTY_PROVENANCE.md','LICENSE','licenses','zig'):
        if not (candidate/name).exists(): (candidate/name).symlink_to(ROOT/name if name not in ('zig','licenses') else SDK/name)
    inp=candidate/'inputs';shutil.copytree(ROOT/'compiler/selfhost',inp/'compiler',dirs_exist_ok=True)
    from recipes import old
    old.pack_prelude(candidate,lambda name,_: (ROOT/'stdlib'/name).read_text())
    ir=inp/'compiler.ll'
    run(SDK/'bin/clythc','emit-llvm',inp/'compiler','-o',ir)
    run(SDK/'libexec/zig-c.sh',ir,*(candidate/'lib'/n for n in ['platform.o','standard.o','allocator.o']),'-g0','-s','-Wno-override-module','-Wl,--gc-sections','-o',candidate/'libexec/frontend')

def audit():
    result={}
    for lane in ('production',LANE):
        release=sdk(lane);cc=release/'libexec/zig-c.sh'
        for name,exe,dirs in [('record',WORK/(lane+'-legacy'),[WORK]),('read',AREA/(lane+'-read'),[WORK/c for c in ('upper32','stride256','shuffled','random64')]),('cold',AREA/(lane+'-cold'),[WORK/'shuffled'])]:
            obj=AREA/'audit.o';run(cc,'-g0','-c',exe.with_suffix('.ll'),'-o',obj)
            renamed=[]
            for o in (obj,release/'lib/platform.o',release/'lib/standard.o'):
                dest=AREA/(o.stem+'-count.o')
                run('objcopy',*[arg for n in ('malloc','calloc','realloc','free') for arg in ('--redefine-sym',n+'=provider_'+n)],o,dest);renamed.append(dest)
            traced=AREA/'counted'
            run(cc,*renamed,ROOT/'experimental/containers/controls/allocation-audit.c',release/'lib/allocator.o','-g0','-Wl,--gc-sections','-o',traced)
            for folder in dirs:
                p=run(traced,cwd=folder,capture_output=True,text=True)
                match=re.search(r'PROVIDER_ALLOC attempts=(\d+) peak=(\d+) live=(\d+) bytes=(\d+)',p.stderr)
                assert match and match.groups()[2:]==('0','0')
                key=name+'/'+folder.name
                counts=list(map(int,match.groups())); result.setdefault(key,{})[lane]=dict(elf=digest(exe),attempts=counts[0],peakRequestedBytes=counts[1],live=counts[2],liveBytes=counts[3])
    for pair in result.values():
        assert all(pair['production'][k]==pair[LANE][k] for k in ('attempts','peakRequestedBytes','live','liveBytes')),pair
    (OUT/'resources.json').write_text(json.dumps(result,indent=2)+'\n')

def dispatchTrace():
    # Observe constructor and commit entrypoints in a diagnostic relink only.
    ir=AREA/(LANE+'-contract.ll');release=sdk(LANE);src=ir.read_text()
    pattern=r'(^define [^\n]*?@(?:f|k\.result|k\.status)\.intrinsic_Buckets[^\n]*?\.{name}\([^\n]*\) [^\n{{]*\{{\nentry:\n)'
    for i,name in enumerate(('stageDenseCopy','acquireDenseChildren','logicalDirectory')):
        src,count=re.subn(pattern.format(name=name),r'\1  call void @observed(i32 '+str(i)+')\n',src,flags=re.M)
        assert count==1,(name,count)
    marked=AREA/'contract-trace.ll';marked.write_text(src+'\ndeclare void @observed(i32)\n')
    c=AREA/'contract-trace.c';c.write_text('#include <stdio.h>\nstatic int seen[3]; void observed(int i){++seen[i];}\n__attribute__((destructor)) static void report(void){fprintf(stderr,"%d %d %d\\n",seen[0],seen[1],seen[2]);}\n')
    traced=AREA/'contract-trace'
    run(release/'libexec/zig-c.sh',marked,c,*(release/'lib'/n for n in ('platform.o','standard.o','allocator.o')),'-g0','-Wl,--gc-sections','-o',traced)
    counts=list(map(int,run(traced,text=True,capture_output=True).stderr.split()))
    assert counts[:2]==[3,2] and counts[2]>=2,counts
    (OUT/'admission.json').write_text(json.dumps(dict(attempts=counts[0],commits=counts[1],directoryCalls=counts[2],diagnosticLLVM=digest(marked),elf=digest(traced)),indent=2)+'\n')

def boundaries():
    # The suites import similarly named modules. Keep their environments isolated.
    child='''import sys
from pathlib import Path
import os
p=Path.cwd()
sys.path.insert(0,str(p/'experimental/clone-locality'))
from qualify import focused
focused("demand-production",Path(os.environ.get("CLYTH_CLONE_OUTPUT",p/"benchmarks/results/experiments/clone-demand")),[p/"experimental/ordered-clone/history.clyth",p/"experimental/clone-demand/contract.clyth",p/"experimental/clone-locality/packed-lifecycle.clyth"])'''
    run(sys.executable,'-B','-c',child,cwd=ROOT)

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('action',choices=['prepare','resources','gates','trace'])
    {'prepare':prepare,'gates':boundaries,'resources':audit,'trace':dispatchTrace}[p.parse_args().action]()
