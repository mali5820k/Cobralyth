#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 Muhammad H. Ali
# SPDX-License-Identifier: MIT
"""Use only the compiled result contract after checking both incoming addresses."""
from pathlib import Path
import subprocess
import sys

compiler=Path(sys.argv[1]).absolute()
work=Path(sys.argv[2]).absolute()
work.mkdir(parents=True)
checks=0
def run(*args, error=None):
    global checks
    p=subprocess.run(args,text=True,capture_output=True,cwd=work)
    with (work/'result.log').open('a') as log:
        log.write(' '.join(map(str,args))+'\n'+p.stderr+p.stdout)
    if error:
        assert p.returncode>0 and error in p.stderr, (args,p.stderr)
    else:
        assert p.returncode==0,(args,p.stdout,p.stderr)
    checks+=1
    return p.stdout

t='Vector<int32>'
for mode,decl in [('share',t+' r = '),('copy',t+' r = view '),('copy','view<'+t+'> r = ')]:
    helper=work/'pick.clyth'
    header=f'module-semantics: {mode}-by-default\n'
    def make(name,body):
        return f'view<{t}> {name}(view<{t}> a, view<{t}> b, bool flag) {{ {body} return r; }}\n'
    build=(compiler,'build-module',helper,'--name','pick','-o','pick.cmod')
    helper.write_text(header+make('choose',decl+'a; if (flag) { r=b; }')+
                      make('both',decl+'a; if (flag) { r=b; } else { r=a; }'))
    run(*build)
    helper.unlink()
    api=run('ar','p','pick.cmod','interface.clyth')
    assert api.count('__kite_returns 1 0;')==2,api
    for fn in ('choose','both'):
        for flag,expected in [('true','a[0]!=7 || b[0]!=33'),('false','a[0]!=33 || b[0]!=9')]:
            start=header+'import pick\nint32 main() { '+t+' a=[7]; '+t+' b=[9]; '+decl+fn+'(a,b,'+flag+'); '
            app=work/'main.clyth'
            args=(compiler,'build',app,'--module','pick=pick.cmod','-o','app')
            app.write_text(start+'r[0]=33; if ('+expected+') { return 1; } return 0; }')
            run(*args)
            run(work/'app')
        for owner in ('a','b'):
            app.write_text(start+owner+'=null; return r[0]; }')
            run(*args,error='CLY2101')
    helper.write_text(header+make('escape',t+' local=[5]; '+decl+'a; if (flag) { r=local; }'))
    run(*build,error='outlives local backing')
print(checks,'conditional result checks passed, including mutation and local escape.')
