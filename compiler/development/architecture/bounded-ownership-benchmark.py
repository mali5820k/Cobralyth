#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 Muhammad H. Ali
# SPDX-License-Identifier: MIT
"""Matched Clyth source microbenchmarks. Timings exclude startup, parsing and output."""
from pathlib import Path
import argparse, hashlib, json, os, statistics as stats, subprocess as sp
parser=argparse.ArgumentParser(description=__doc__)
parser.add_argument('compiler',type=Path)
parser.add_argument('output',type=Path)
parser.add_argument('--previous',type=Path,help='Optional earlier SDK compiler for the unchanged group case')
parser.add_argument('--cpu',type=int,default=min(os.sched_getaffinity(0)))
parser.add_argument('--build-only',action='store_true')
parser.add_argument('--iterations',type=int,default=10000000)
parser.add_argument('--pairs',type=int,default=21)
args=parser.parse_args()
out=args.output.resolve()
out.mkdir(parents=True,exist_ok=True)
assert 0<args.iterations<=100000000 and args.pairs>2
common="""
int32 trace=0;
void retire(int32 v){trace=(trace*31+v)%10000019;}
"""
main="""
int32 main(){
    ProcessControl args=new ProcessControl();
    int32 n=0;
    int32 i=0;
    int32 c=args.argumentByte(1,i);
    while(c>=48 && c<=57){
        n=n*10+c-48;i=i+1;c=args.argumentByte(1,i);
    }
    uint64 start=monotonicNanos();
    int32 answer=read(n);
    uint64 elapsed=monotonicNanos()-start;
    emitNumber(answer);emitByte(32);emitNumber(trace);emitByte(32);
    emitNumber(cast<int32>(elapsed));emitByte(10);return 0;
}
"""
def source(style,kind):
    hook='void on_free(){retire(this.n);}' if kind=='cleanup' else ''
    init='''int32 left=1; int32 right=2;'''
    if style!='scalar':
        init='Box a=new Box();a.n=1;Box b=new Box();b.n=2;'
        for dst,src in [('left','a'),('right','b')]:
            init+=('view<Box> ' if style=='full' else 'Box ')+dst+'='+('view ' if style=='short' else '')+src+';'
    prog=common+'struct Box { int32 n; '+hook+' }\nint32 read(int32 n){'+init+'''
    int32 i=0;
    while(i<n){
        i=i+1;
        Box x=new Box();x.n=(left.n*17+right.n+3)%65521;
        Box y=new Box();y.n=(right.n*13+left.n+7)%65521;
        left=x;
        if(x.n%4==0){continue;}
        right=y;
    }
    return left.n*1000+right.n;
}
'''
    if kind=='group':prog=prog.replace('if(x.n%4==0){continue;}','')
    if style=='scalar':
        prog=prog.replace('Box x=new Box();x.n=', 'int32 x=').replace('Box y=new Box();y.n=','int32 y=').replace('.n','').replace('retire(this);','retire(this.n);')
        if hook:
            prog=prog.replace('int32 i=0;', 'bool hasRight=false;int32 i=0;').replace(
                'left=x;', 'if(i>1){retire(left);}left=x;').replace(
                'continue;', 'retire(y);continue;').replace('right=y;', 'if(hasRight){retire(right);}right=y;hasRight=true;').replace(
                'return left', 'if(hasRight){retire(right);}if(n>0){retire(left);}retire(2);retire(1);return left')
    return 'module-semantics: share-by-default\n'+prog+main

def build(kind,style):
    p=out/(kind+'-'+style)
    src=p.with_suffix('.clyth')
    src.write_text(source('implicit' if style=='prior' else style,kind))
    cc=args.previous if style=='prior' else args.compiler
    sp.run([cc,'build',src,'--emit-llvm',p.with_suffix('.ll'),'-o',p],check=True)
    original=sp.check_output(['objcopy','-O','binary','--only-section=.text',p,'/dev/stdout'])
    p.with_suffix('.asm').write_bytes(sp.check_output(['objdump','-d',p]))
    return hashlib.sha256(original).hexdigest()
def invoke(kind,style,n):
    p=out/(kind+'-'+style)
    answer,trace,nanos=map(int,sp.check_output([p,str(n)],timeout=12,text=True).split())
    assert nanos>=0
    return (answer,trace),nanos
def oracle(n,hook):
    a,b=1,2
    drops=[];have=False
    for i in range(n):
        x,y=(a*17+b+3)%65521,(b*13+a+7)%65521
        if i:drops.append(a)
        a=x
        if x%4==0:drops.append(y)
        else:
            if have:drops.append(b)
            b=y;have=True
    if have:drops.append(b)
    if n:drops.append(a)
    drops.extend([2,1])
    trace=0
    if hook=='cleanup':
        for value in drops:trace=(trace*31+value)%10000019
    return a*1000+b,trace
kinds=['group','split','cleanup']
styles=['implicit','short','full']
hashes={}
for kind in kinds:
    hashes[kind]={style:build(kind,style) for style in styles+['scalar']}
    if args.previous and kind=='group':hashes[kind]['prior']=build(kind,'prior')
    assert len({hashes[kind][s] for s in styles})==1
    for n in [0,1,2,13,2003]:
        expected=invoke(kind,'scalar',n)[0] if kind=='group' else oracle(n,kind)
        for s in hashes[kind]:assert invoke(kind,s,n)[0]==expected,(kind,n,s)
    print(kind,hashes[kind],flush=True)
(out/'hashes.json').write_text(json.dumps(hashes,indent=2)+'\n')
if args.build_only:raise SystemExit
os.sched_setaffinity(0,{args.cpu})
n=args.iterations
data={'cpu':args.cpu,'iterations':n,'pairs':args.pairs,'cases':{}}
def summary(v):
    q=stats.quantiles(v,n=4,method='inclusive')
    return [round(q[0],4),round(stats.median(v),4),round(q[2],4)]
for kind in kinds:
    samples=[]
    expected=invoke(kind,'scalar',n)[0]
    for i in range(args.pairs+4):
        row={}
        for style in (['scalar','implicit'] if i%2==0 else ['implicit','scalar']):
            value,ns=invoke(kind,style,n)
            assert value==expected and ns>0
            row[style]=ns/n
        if i>=4:samples.append(row)
    report={style:summary([p[style] for p in samples]) for style in samples[0]}
    report['delta']=summary([p['implicit']-p['scalar'] for p in samples])
    report['percent']=summary([100*(p['implicit']/p['scalar']-1) for p in samples])
    print(kind,expected,report,flush=True)
    data['cases'][kind]=dict(checksum=expected,ns_per_iteration=samples,summary=report)
(out/'timing.json').write_text(json.dumps(data,indent=2)+'\n')
