# SPDX-FileCopyrightText: 2022 Muhammad H. Ali (mali5820k)
# SPDX-License-Identifier: MIT
"""Verify the comparator unwind, every allocation ordinal and the stale-view diagnostic."""
import json
import re
import subprocess
from notices import attach
from audit import AREA, ROOT, SDK, CC, SRC, env, family, rename, run

def verify():
    out=AREA/'ownership';out.mkdir(exist_ok=True)
    body='\n'.join((SRC/f).read_text() for f in ['rust-sort.clyth','glide.clyth','adaptive.clyth','ownership.clyth'])
    source=out/'test.clyth';source.write_text(body)
    cli=SDK/'bin/clythc'
    run(cli,'build',source,'--emit-llvm',out/'app.ll','-o',out/'app')
    attach(out/'app',False)
    run(CC,'-c',out/'app.ll','-o',out/'orig.o')
    mapping={k:'__wrap_'+('descriptor_' if k in ('malloc','calloc') else '')+k for k in family}
    mapping.update({k:'__wrap_'+k for k in ['clyth_acquire_cell','clyth_release_cell']})
    rename(out/'orig.o',out/'app.o',mapping)
    for name in ['platform','standard']:
        rename(SDK/f'lib/{name}.o',out/(name+'.o'),{k:v for k,v in mapping.items() if k in family})
    run(CC,'-c',ROOT/'tests/conformance/audit.c','-o',out/'audit.o')
    run(CC,out/'app.o',out/'platform.o',out/'standard.o',out/'audit.o',SDK/'lib/allocator.o','-o',out/'instrumented')
    attach(out/'instrumented',False)
    rows=[]
    def observe(mode,stop,extra):
        (out/'mode.bin').write_bytes(bytes([mode,stop]))
        p=subprocess.run([out/'instrumented'],cwd=out,env=env|extra,capture_output=True,text=True)
        m=re.search(r'CLEANUP live=0 acquired=(\d+) released=(\d+)',p.stderr)
        if not m or m[1]!=m[2] or p.returncode not in (0,1):raise ValueError((mode,stop,extra,p))
        if p.returncode==0 and p.stdout not in ('rollback','commit'):raise ValueError(p)
        rows.append(dict(mode=mode,stop=stop,inject=extra,exit=p.returncode,stdout=p.stdout,stderr=p.stderr))
        return p
    for mode in (1,2,4,6,7):
        p=observe(mode,0,{'CLYTH_AUDIT_REPORT_DESCRIPTORS':'1','CLYTH_AUDIT_REPORT_REALLOCS':'1'})
        assert p.returncode==0 and p.stdout=='commit' and 'acquired=59 released=59' in p.stderr
        for stop in [1,39,60,125]:
            q=observe(mode,stop,{})
            assert q.returncode==0 and q.stdout=='rollback' and 'acquired=59 released=59' in q.stderr
        for var,pattern in [('CLYTH_AUDIT_FAIL_DESCRIPTOR_AT','descriptor-attempts'),('CLYTH_AUDIT_FAIL_REALLOC_AT','growth-attempts')]:
            total=int(re.search(pattern+r' (\d+)',p.stderr)[1])
            for i in range(1,total+1):
                q=observe(mode,0,{var:str(i)})
                assert q.returncode==1 or q.stdout=='rollback',(mode,var,i,q)
    bad=out/'expired.clyth'
    bad.write_text(body.replace('if (saved.id != 17','rows.clear(); if (saved.id != 17'))
    q=subprocess.run([cli,'build',bad,'-o',out/'invalid'],env=env,capture_output=True,text=True)
    assert q.returncode!=0 and 'use after transfer or destruction' in q.stderr,q
    (out/'results.json').write_text(json.dumps(dict(executions=rows,invalid_diagnostic=q.stderr),indent=2)+'\n')
    print(len(rows),'native lifetime executions passed')
if __name__=='__main__':verify()
