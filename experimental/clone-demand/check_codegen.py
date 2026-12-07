# SPDX-FileCopyrightText: 2022 Muhammad H. Ali (mali5820k)
# SPDX-License-Identifier: MIT
"""Fingerprint the mutable client and count constructor paths in separate diagnostic binaries."""
import gzip
import hashlib
import json
import re
from panel import AREA,WORK,OUT,ROOT,BASE,digest,run,sdk
LANE='demand-production'

def fingerprint():
    data={}
    for lane in ('production',BASE,LANE):
        asm=AREA/(lane+'-fixed.s');release=sdk(lane)
        run(release/'libexec/zig-c.sh','-S','-g0',WORK/(lane+'-fixed.ll'),'-o',asm,capture_output=True)
        text=asm.read_text()
        func=re.search(r'^f\.main:.*?^\s*\.size\s+f\.main,[^\n]*',text,re.S|re.M)[0]
        # Canonicalize a literal only by the exact data directives at its definition.
        def literal(m):
            body=re.search('^'+re.escape(m[0])+r':\n(.*?)^\s*\.size\s+'+re.escape(m[0])+',',text,re.S|re.M)[1]
            return 'literal_'+hashlib.sha256(body.encode()).hexdigest()
        normalized=re.sub(r'\.Llit\d+',literal,func)
        normalized=re.sub(r'\.L(BB|func_end|CPI|tmp|JTI)\d+',r'.L\1',normalized)
        lines=[s.split('#')[0].strip() for s in normalized.splitlines()]
        code='\n'.join(s for s in lines if s and not s.startswith('.') and not s.endswith(':'))
        (OUT/(lane+'-mutable-main.s.gz')).write_bytes(gzip.compress(func.encode(),mtime=0))
        data[lane]=dict(instructions=len(code.splitlines()),normalized=hashlib.sha256(code.encode()).hexdigest(),llvm=digest(WORK/(lane+'-fixed.ll')),assembly=digest(asm))
    assert data[LANE]['normalized']==data[BASE]['normalized']
    (OUT/'mutable-code.json').write_text(json.dumps(data,indent=2)+'\n')

def count():
    release=sdk(LANE);report={}
    for use in ('read','cold'):
        ir=AREA/(LANE+'-'+use+'.ll');src=ir.read_text()
        names=['stageDenseCopy','acquireDenseChildren','logicalDirectory']
        for i,name in enumerate(names):
            p=r'(^define [^\n]*?@k\.(?:result|status)\.intrinsic_Buckets[^\n]*?\.'+name+r'\([^\n]*\) [^\n{]*\{\nentry:\n)'
            src,n=re.subn(p,r'\1  call void @observed(i32 '+str(i)+')\n',src,flags=re.M);assert n==1
        marked=AREA/(use+'-trace.ll');marked.write_text(src+'\ndeclare void @observed(i32)\n')
        exe=AREA/(use+'-trace');c=AREA/'contract-trace.c'
        run(release/'libexec/zig-c.sh',marked,c,*(release/'lib'/n for n in ('platform.o','standard.o','allocator.o')),'-g0','-Wl,--gc-sections','-o',exe,capture_output=True)
        for case in ('upper32','shuffled','stride256','random64'):
            actual=list(map(int,run(exe,cwd=WORK/case,text=True,capture_output=True).stderr.split()))
            expect=[0,0,0] if use=='cold' else [1,int(case!='random64'),0]
            assert actual==expect,(use,case,actual)
            report[use+'/'+case]=dict(zip(names,actual))
    (OUT/'workload-admission.json').write_text(json.dumps(report,indent=2)+'\n')
if __name__=='__main__':fingerprint();count()
