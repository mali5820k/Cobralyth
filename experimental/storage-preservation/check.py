# SPDX-FileCopyrightText: 2022 Muhammad H. Ali (mali5820k)
# SPDX-License-Identifier: MIT
"""Check the storage contracts and reuse the public table qualification gate."""
import hashlib
import json
import os
import re
import subprocess
import sys
from pathlib import Path
from candidate import BASE, HERE, ROOT, WORK

def check(lane):
    cli=WORK/(lane+'-sdk')/'bin/clythc'
    def run(*cmd):return subprocess.run(cmd,check=True,capture_output=True)
    def body(ir,name):
        return re.search(r'^define [^\n]*@k.result\.'+re.escape(name)+r'\([^\n]+\n.*?^}',ir,re.M|re.S)[0]
    report={}
    for name,expect in [('observer',0),('effects',0),('array',0),('array-failure',1)]:
        path=HERE/(name+'.clyth'); lanes={}
        for ident,tool in [('baseline',BASE/'bin/clythc'),(lane,cli)]:
            binary=WORK/(name+'-'+ident);ir=binary.with_suffix('.ll')
            run(tool,'build',path,'-o',binary,'--emit-llvm',ir)
            proc=subprocess.run([binary],capture_output=True)
            assert proc.returncode==expect,(proc.returncode,proc.stderr)
            lanes[ident]=dict(exit=proc.returncode,stderr=proc.stderr.decode(),irSha256=hashlib.sha256(ir.read_bytes()).hexdigest())
            code=ir.read_text()
            if name in ('observer','effects'):
                functions=['observe','change','Sample.position','through'] if name=='observer' else ['even','odd','dynamic','globalEffect','thrower','unrelated']
                for fn in functions:
                    text=body(code,fn);lines=text.splitlines()
                    clones=text.count('call ptr @text.clone(')
                    lanes[ident][fn]=dict(header=lines[0],clones=clones)
                    if ident!=lane:continue
                    if fn in ('observe','unrelated'):assert clones==0,(fn,clones)
                    if fn=='change':assert clones==1
                    if fn in ('even','odd','through','Sample.position'):assert 'memory(argmem: read)' in lines[0],lines[0]
                    if fn in ('dynamic','globalEffect','thrower'):assert 'memory(' not in lines[0],lines[0]
            if name=='array':
                for fn,eligible in [('stable',True),('rebind',False)]:
                    text=body(code,fn);n=text.count('call i32 @dir.size');lanes[ident][fn]=n
                    if ident==lane:assert (n==0)==eligible,(fn,n)
        assert lanes['baseline']['stderr']==lanes[lane]['stderr'],lanes
        report[name]=lanes
    (WORK/(lane+'-focused.json')).write_text(json.dumps(report,indent=2)+'\n')

if __name__=='__main__':
    check(sys.argv[1])
