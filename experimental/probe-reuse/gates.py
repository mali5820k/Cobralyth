# SPDX-FileCopyrightText: 2022 Muhammad H. Ali (mali5820k)
# SPDX-License-Identifier: MIT
"""Exercise table qualification, then inject failure into each new application path."""
import json
import os
import re
import subprocess
import sys
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2];HERE=Path(__file__).resolve().parent
W=ROOT/'.build/probe-reuse'
os.environ.update(CLYTH_TABLE_WORK=str(W),CLYTH_TABLE_BASE=str(ROOT/'dist/releases'/json.loads((ROOT/'tests/release/v1-table-provenance.json').read_bytes())['release']),TMPDIR=str(W/'tmp'),ZIG_GLOBAL_CACHE_DIR=str(ROOT/'.build/clythc/zig-global'),ZIG_LOCAL_CACHE_DIR=str(ROOT/'.build/clythc/zig-local'))
sys.path.insert(0,str(ROOT/'experimental/table-study'))
from qualify import qualify
def test(lane):
    sdk=W/(lane+'-sdk');(sdk/'tmp').mkdir(exist_ok=True)
    def run(*args):
        p=subprocess.run(args,capture_output=True)
        if p.returncode:raise RuntimeError((args,p.returncode,p.stderr.decode(errors="replace")))
        return p
    qualify(lane,sealed_grouped=True)
    report={}
    for case in ('fusion-contract','dense-ownership','observable-key','clone-prefix'):
        out=W/('gate-'+lane+'-'+case);ir=out.with_suffix('.ll')
        run(sdk/'bin/clythc','build',HERE/(case+'.clyth'),'--emit-llvm',ir,'-o',out);run(out)
        cc=sdk/'libexec/zig-c.sh';o=out.with_suffix('.o');run(cc,'-g0','-c',ir,'-o',o);objs=[]
        for src in (o,sdk/'lib/platform.o',sdk/'lib/standard.o'):
            dest=W/(lane+'-'+src.stem+'.audit.o')
            run('objcopy',*[arg for n in ('malloc','free','calloc','realloc') for arg in ('--redefine-sym',n+'=provider_'+n)],src,dest);objs.append(dest)
        audit=out.with_suffix('.audit')
        run(cc,*objs,ROOT/'experimental/containers/controls/allocation-audit.c',sdk/'lib/allocator.o','-g0','-s','-Wl,--gc-sections','-o',audit)
        ordinals=[0];rows=[]
        for i in ordinals:
            p=subprocess.run([audit],env=os.environ|{'PROVIDER_FAIL_AT':str(i)},capture_output=True,text=True)
            m=re.search(r'PROVIDER_ALLOC attempts=(\d+) peak=(\d+) live=(\d+) bytes=(\d+)',p.stderr)
            assert m and p.returncode==int(i>0) and m[3]==m[4]=='0',(lane,case,i,p.stderr)
            if i==0:
                limit=int(m[1])
                if case=='clone-prefix':
                    # Fixed seed, boundary failures and interior failures of both independent clones.
                    import random
                    ordinals.extend(sorted(set([1,2,limit-1,limit,*random.Random(871).sample(range(3,limit-1),64)])))
                else:ordinals.extend(range(1,limit+1))
            rows.append([i,p.returncode,*map(int,m.groups())])
        report[case]=rows
    (W/('extra-'+lane+'.json')).write_text(json.dumps(report)+'\n')
if __name__=='__main__':
    for lane in sys.argv[1:]:test(lane)
