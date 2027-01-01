#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 Muhammad H. Ali
# SPDX-License-Identifier: MIT
"""Check observable lifetime, cleanup and native code across borrow spellings."""
from pathlib import Path
import hashlib
import re
import subprocess as sp
import sys

cc,out=(Path(p).resolve() for p in sys.argv[1:])
out.mkdir(parents=True, exist_ok=True)
def bind(program,style):
    def decl(m):
        t,n,source=m.groups()
        if style=='full':return f'view<{t}> {n}={source};'
        prefix='view ' if style=='short' else ''
        return f'{t} {n}={prefix}{source};'
    return re.sub(r'BIND (\w+) (\w+)=([\w.]+);',decl,program)

def check(name,program,error=None,copy=False,flags=()):
    hashes=set()
    for style in (('short','full') if copy else ('implicit','short','full')):
        stem=out/(name+'-'+style)
        src=stem.with_suffix('.clyth')
        src.write_text('module-semantics: '+('copy' if copy else 'share')+'-by-default\n'+bind(program,style))
        r=sp.run([cc,'build',src,*flags,'--emit-llvm',stem.with_suffix('.ll'),'-o',stem],
                 capture_output=True,text=True)
        stem.with_suffix('.log').write_text(r.stdout+r.stderr)
        if error:
            assert r.returncode and error in r.stderr,(name,style,r.stderr)
            continue
        assert not r.returncode,(name,style,r.stderr)
        sp.run([stem],check=True,timeout=6)
        native=sp.check_output(['objcopy','-O','binary','--only-section=.text',stem,'/dev/stdout'])
        hashes.add(hashlib.sha256(native).hexdigest())
    assert error or len(hashes)==1,(name,hashes)
    print(name,error or hashes.pop(),flush=True)

head="""
int32 drops=0;
int32 trace=0;
exception Stop { Before, After }
struct Box {
    int32 n;
    void on_free(){drops=drops+1;trace=trace*10+this.n;}
}
"""
base="""
int32 read(int32 n){
    Box a=new Box();a.n=1;
    Box b=new Box();b.n=2;
    BIND Box left=a;
    BIND Box right=b;
    int32 i=0;
    while(i<n){
        i=i+1;
        Box x=new Box();x.n=left.n+2;
        Box y=new Box();y.n=right.n+2;
        left=x;right=y;
    }
    return left.n*10+right.n;
}
"""
def verify(program,rows):
    body='int32 main(){\n'
    for i,(size,value,trace) in enumerate(rows,1):
        body+='    trace=0;drops=0;\n'
        if isinstance(value,int):
            body+=f'    if(read({size})!={value}){{return {i};}}\n'
        else:
            body+=f'    try {{read({size});return {i};}}catch(Stop.{value} e){{}}\n'
        body+=f'    if(trace!={trace} || drops!={len(str(trace))}){{return {i+10};}}\n'
    return program+body+'    return 0;\n}\n'
pair=head+base
tail='left=x;right=y;'
split=pair.replace(tail,'left=x;if(i==2){continue;}right=y;')
rows=[(0,12,21),(1,34,4321),(2,54,364521),(3,76,36546721)]
check('split',verify(split,rows))
choice=pair.replace(tail,'if(i==2){left=x;}else{right=y;}')
check('choice',verify(choice,[(0,12,21),(1,14,3421),(2,34,364321),(3,36,36456321)]))
nested=pair.replace('while(i<n){','while(i<n){while(i<n){').replace(tail,tail+'}')
check('nested',verify(nested,[(0,12,21),(1,34,4321),(2,56,346521),(3,78,34568721)]))
check('nested-split',verify(nested.replace(tail,'left=x;if(i==2){continue;}right=y;'),rows))
for name,stmt,v in [('break','break;',54),('early','return left.n;',5),('throw','raise Stop.After("after");','After')]:
    check(name,verify(split.replace('continue;',stmt),[(0,12,21),(1,34,4321),(3,v,364521)]))
check('before',verify(pair.replace(tail,'if(i==2){raise Stop.Before("before");}left=x;if(i==3){break;}right=y;'),
                      [(0,12,21),(1,34,4321),(3,'Before',654321)]))
check('observed',verify(split.replace('left=x;', 'left=x;if(left.n!=x.n){return 99;}'),rows))
check('same-origin',verify(split.replace('right=b;','right=a;'),[(0,11,21),(1,33,3321),(2,53,353521)]))
ctor=head.replace('int32 n;', '''int32 n;
    constructor(int32 v){this.n=v;if(v==6){raise Stop.Before("second");}}''')
partial=base.replace('Box y=new Box();y.n=right.n+2;', 'left=x;Box y=new Box();y.n=right.n+2;').replace(tail,'if(i==3){break;}right=y;')
for name,value in [('a','1'),('b','2'),('x','left.n+2'),('y','right.n+2')]:
    partial=partial.replace(f'{name}=new Box();{name}.n={value};',f'{name}=new Box({value});')
check('failed-second',verify(ctor+partial,[(1,34,4321),(2,'Before',34521)]))
for owner in ('a','b'):
    check('ended-'+owner,verify(split.replace('return left.n',owner+'=null;return left.n'),rows),'CLY2101')
check('escape',split.replace('int32 read','view<Box> read').replace('return left.n*10+right.n;',
      'return right;')+'int32 main(){return 0;}','CLY2103')
check('copy-scope',verify(split,rows),'CLY1000',copy=True)
alternative=head+"""
int32 read(int32 n){
    Box a=new Box();a.n=1;
    BIND Box left=a;
    int32 i=0;
    while(i<n){
        i=i+1;
        Box x=new Box();x.n=i*2;
        Box y=new Box();y.n=i*2+1;
        if(i==2){left=x;}else{left=y;}
    }
    return left.n;
}
"""
check('alternatives',verify(alternative,[(0,1,1),(1,3,231),(2,4,23541),(3,7,2354671)]))
region="""
struct Box { int32 n; }
int32 read(int32 n){
    Box a=new Box();a.n=1;
    Box b=new Box();b.n=2;
    BIND Box left=a;
    BIND Box right=b;
    int32 i=0;
    while(i<4){
        i=i+1;
        Box x=new Box();x.n=i;
        if(i==n){left=x;}
        if(i==1){right=x;}
    }
    left.n=9;
    return left.n*10+right.n;
}
int32 main(){if(read(1)!=99){return 1;}if(read(4)!=91){return 2;}if(read(0)!=91){return 3;}return 0;}
"""
check('overlap',region)
check('overlap-break',region.replace('if(i==1){right=x;}','if(i==1){right=x;}if(i==2){break;}'))
# With no trips right still denotes the seed b (2). With one trip both
# names select x. On later trips the first object must keep its own value.
dynamic = region.replace('i<4', 'i<n').replace('read(0)!=91', 'read(0)!=92')
dynamic = dynamic.replace('return 3;}return 0;', 'return 3;}if(read(4096)!=91){return 4;}return 0;')
check('overlap-dynamic', dynamic)
check('overlap-65', region.replace('i<4', 'i<65'))
# A counter edit disables the counted plan. A bounded number of live
# objects is sufficient even though the induction proof no longer holds.
check('overlap-counter', region.replace('x.n=i;', 'x.n=i;if(i==2){i=i+1;}'))
check('overlap-dtor',region.replace('struct Box { int32 n; }',head),'overlapping loop borrows')
check('overlap-escape',region.replace('int32 read','view<Box> read').replace('return left.n*10+right.n;',
      'return right;').split('int32 main()')[0]+'int32 main(){return 0;}','CLY2103')
# Mutating the source after publication must affect the selected destination
# and vice versa. Count and order alone would miss an accidental copy.
for name,update in [('source-write','x.n=left.n+1;'),('destination-write','left.n=x.n+1;')]:
    check(name,verify(split.replace('left=x;','left=x;'+update+'if(x.n!=left.n){return 91;}'),
                      [(0,12,21),(1,44,4421),(2,74,464721)]))
# Each allocation has a different ID. Exercise both possible assignments
# independently, including a throw between them and another after both.
unique=pair.replace('x.n=left.n+2;', 'x.n=i*2+1;').replace('y.n=right.n+2;', 'y.n=i*2+2;')
def expected(n,fail):
    trace=[]
    left,right=1,2
    value=None
    for i in range(1,n+1):
        x,y=i*2+1,i*2+2
        if i!=2:
            if left!=1:trace.append(left)
            left=x
        if i==fail and fail==2:
            value='Before'
        elif i!=1:
            if right!=2:trace.append(right)
            right=y
        if i==fail and fail==3:value='After'
        if right!=y:trace.append(y)
        if left!=x:trace.append(x)
        if value:break
    if right!=2:trace.append(right)
    if left!=1:trace.append(left)
    trace.extend([2,1])
    assert sorted(trace)==list(range(1,2*i+3)) if n else trace==[2,1]
    return n,value or left*10+right,int(''.join(map(str,trace)))
for fail in [0,2,3]:
    body='if(i!=2){left=x;}'
    if fail==2:body+='if(i==2){raise Stop.Before("partial");}'
    body+='if(i!=1){right=y;}'
    if fail==3:body+='if(i==3){raise Stop.After("published");}'
    check('distinct-'+str(fail),verify(unique.replace(tail,body),[expected(n,fail) for n in range(4)]))
