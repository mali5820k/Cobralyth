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
rows=[(0,12,21),(1,34,4321),(3,78,43658721)]
check('pair',verify(pair,rows))
check('continue',verify(pair.replace(tail,tail+'continue;'),rows))
check('swap-order',verify(pair.replace(tail,'right=y;left=x;'),rows))
check('break',verify(pair.replace(tail,tail+'break;'),[(0,12,21),(3,34,4321)]))
check('skip',verify(pair.replace(tail,'if(i==2){continue;}'+tail),[(3,56,65436521)]))
for label,stmt,answer in [('early','return left.n;',3),('stop','break;',34),('raise','raise Stop.After("late");','After')]:
    check(label,verify(pair.replace(tail,'if(i==2){'+stmt+'}'+tail),[(3,answer,654321)]))
ctor=head.replace('int32 n;', '''int32 n;
    constructor(int32 v){this.n=v;if(v==6){raise Stop.Before("second");}}''')
partial=base
for name,value in [('a','1'),('b','2'),('x','left.n+2'),('y','right.n+2')]:
    partial=partial.replace(f'{name}=new Box();{name}.n={value};',f'{name}=new Box({value});')
check('failed-second',verify(ctor+partial,[(1,34,4321),(2,'Before',54321)]))
third=base.replace('int32 i=0;', 'Box c=new Box();c.n=3;BIND Box last=c;int32 i=0;').replace(
    'n+2;', 'n+3;').replace(tail,'Box z=new Box();z.n=last.n+3;last=z;'+tail).replace(
    'left.n*10+right.n;', 'left.n*100+right.n*10+last.n;')
check('three',verify(head+third,[(0,123,321),(1,456,654321),(2,789,654987321)]))
check('same-origin',verify(pair.replace('right=b;', 'right=a;'),[(0,11,21),(2,55,335521)]))
check('copy-scope',verify(pair,rows),'CLY1000',copy=True)
for owner in ('a','b'):
    check('ended-'+owner,verify(pair.replace('return left.n',owner+'=null;return left.n'),rows),'CLY2101')
check('independent',verify(pair.replace('return left.n*10+right.n;', 'a=null;return right.n;'),[(0,2,12),(2,6,431652)]))
check('escape',pair.replace('int32 read','view<Box> read').replace('return left.n*10+right.n;',
      'return right;')+'int32 main(){return 0;}','CLY2103')

environment="""
struct Step {
    int32 delta;
    void on_free(){drops=drops+1;trace=trace*10+this.delta;}
}
struct Action {
    view<Box> receiver;
    view<Step> state;
    void(view<Box>,view<Step>) preserves_backing fire;
    constructor(view<Box> target,view<Step> context,void(view<Box>,view<Step>) preserves_backing fn){
        this.receiver=target;
        this.state=context;
        this.fire=fn;
    }
}
"""
advance="""
void advance(view<Box> target,view<Step> context){
    target.n=target.n+context.delta;
    context.delta=context.delta+1;
}
"""
borrowed="""
int32 read(){
    Box a=new Box();a.n=1;
    Step b=new Step();b.delta=2;
    BIND Box left=a;
    BIND Step right=b;
    Action saved=new Action(left,right,advance);
    left=null;right=null;
    saved.fire();
    if(a.n!=3 || b.delta!=3){return 1;}
    b.delta=4;
    saved.fire();
    return a.n*10+b.delta;
}
int32 main(){
    if(read()!=75 || trace!=57 || drops!=2){return 1;}
    return 0;
}
"""
capture=head+environment+advance+borrowed
check('capture',capture)
check('capture-copy',capture,copy=True)
check('projected',capture.replace('b.delta=4;', 'saved.state.delta=4;'))
check('rebound',capture.replace('left=null;right=null;', 'Step newer=new Step();newer.delta=8;right=newer;').replace(
    'return a.n*10', 'if(right.delta!=8){return 2;}return a.n*10').replace('trace!=57 || drops!=2','trace!=857 || drops!=3'))
for name,change,diag in [('context-end','b=null;', 'CLY2101'), ('receiver-end','a=null;', 'CLY2101'),
                         ('context-replace','b=new Step();','CLY2101'),
                         ('remove','saved=null;', 'CLY2103'), ('context-rebind','saved.state=b;', 'cannot be rebound'),
                         ('context-branch','if(a.n==3){b=null;}', 'CLY2101')]:
    check(name,capture.replace('b.delta=4;',change),diag)
check('readonly',capture.replace('preserves_backing',''),'read-only callback')
check('hidden-write',capture.replace('target.n=target.n+context.delta;', 'target.n=target.n+trace;'),'must preserve')
check('bad-escape',head+environment+advance+"""
Action escape(view<Box> x){
    Step y=new Step();BIND Step held=y;
    return new Action(x,held,advance);
}
int32 main(){return 0;}
""",'CLY2103')
throwing=advance.replace('context.delta=context.delta+1;', 'context.delta=context.delta+2;raise Stop.After("stop");')
check('capture-throw',head+environment+throwing+borrowed.replace(
    'if(read()!=75 || trace!=57 || drops!=2){return 1;}',
    'try {read();return 1;}catch(Stop.After e){} if(trace!=43 || drops!=2){return 2;}'))

# The callback can own distinct state while borrowing its receiver. Adoption
# is a normal constructor transfer. Disposing the holder releases that state.
owned_env=environment.replace('view<Step> state;', 'Step state;').replace(
    'view<Step> context,void','Step context,void').replace('this.state=context;', 'this.state=context.transfer();')
bind_state="""
Action bind(view<Box> x){
    Step y=new Step();y.delta=2;
    return new Action(x,y,advance);
}
"""
invoke="""
int32 read(){
    Box a=new Box();a.n=1;
    BIND Box left=a;
    Action saved=bind(left);
    left=null;
    saved.fire();
    if(a.n!=3 || saved.state.delta!=3 || drops!=0){return 1;}
    saved.fire();
    if(a.n!=6 || saved.state.delta!=4 || drops!=0){return 2;}
    saved=null;
    if(drops!=1 || trace!=4){return 3;}
    return a.n;
}
int32 main(){
    if(read()!=6 || trace!=46 || drops!=2){return 1;}
    return 0;
}
"""
owned=head+owned_env+advance+bind_state+invoke
check('owned',owned)
check('owned-copy',owned,copy=True)
check('owned-throw',owned.replace(advance,throwing).replace(
    'if(read()!=6 || trace!=46 || drops!=2){return 1;}',
    'try {read();return 1;}catch(Stop.After e){} if(trace!=43 || drops!=2){return 2;}'))
check('owned-expired',owned.replace('left=null;', 'left=null;a=null;'),'CLY2101')
check('owned-projection',owned.replace('saved=null;', 'BIND Step prior=saved.state;saved=null;').replace(
    'return a.n;', 'return prior.delta;'),'CLY2101')
transfer=owned.replace('Action saved=bind(left);', '''Step value=new Step();value.delta=2;
    BIND Step alias=value;
    Action saved=new Action(left,value,advance);''').replace('saved.state.delta','alias.delta')
check('transfer',transfer)
check('transfer-ended',transfer.replace('return a.n;', 'return alias.delta;'),'CLY2101')
check('moved',transfer.replace('alias.delta','value.delta'),'CLY2103')

# Identical types do not imply identical objects. Aliasing is also legal.
same=head+environment[environment.index('struct Action'):].replace('Step','Box')+advance.replace(
    'Step','Box').replace('delta','n')+borrowed.replace('Step','Box').replace('delta','n')
check('identical-type',same)
check('same-object',same.replace('right=b;', 'right=a;').replace('a.n!=3 || b.n!=3','a.n!=3 || b.n!=2').replace(
    '!=75 || trace!=57','!=74 || trace!=47'))
check('same-object-expired',same.replace('right=b;', 'right=a;').replace('left=null;', 'left=null;a=null;'),'CLY2101')

# Select the environment and the receiver in the same iteration, then
# observe both mutations and check all destructor identities on every path.
loop=base.replace('Box b=new Box();b.n=2;', 'Step b=new Step();b.delta=2;').replace(
    'Box right=b;', 'Step right=b;').replace('Box y=new Box();y.n=right.n+2;', 'Step y=new Step();y.delta=right.delta+2;').replace(
    'return left.n*10+right.n;', '''Action saved=new Action(left,right,advance);
    saved.fire();
    return left.n*10+right.delta;''')
both=head+environment+advance+loop
check('combined',verify(both,[(0,33,33),(1,75,5721),(2,117,438121)]))
check('combined-break',verify(both.replace(tail,tail+'break;'),[(0,33,33),(3,75,5721)]))
check('combined-throw',verify(both.replace(advance,throwing),[(0,'After',43),(1,'After',6721)]))
check('combined-expired',verify(both.replace('saved.fire();','b=null;saved.fire();'),rows),'CLY2101')

# A copy-mode module owns the registration layout and the invocation.
# Its caller supplies the actual checked code pointer and both lifetimes.
src=out/'actions.clyth'
module=src.with_suffix('.cmod')
src.write_text('module-semantics: copy-by-default\n'+head+environment+"""
int32 observed(){return trace;}
int32 released(){return drops;}
void deliver(view<Action> action){action.fire();}
""")
sp.run([cc,'build-module',src,'--name','actions','-o',module],check=True)
flags=('--module','actions='+str(module))
client='import actions\n'+advance+borrowed.replace('saved.fire();','deliver(saved);').replace(
    'trace!=57 || drops!=2','observed()!=57 || released()!=2')
check('imported',client,flags=flags)
check('imported-copy',client,copy=True,flags=flags)
check('imported-expired',client.replace('b.delta=4;', 'b=null;'),'CLY2101',flags=flags)

# A worker borrowing only the captured state also excludes an invocation
# until the join. The callback's receiver remains independently live.
worker=head+environment+advance+"""
void update(view<Step> item){item.delta=2;}
clythroutine runEdit(view<Step> item,void(view<Step>) preserves_backing fn) -> int32 {
    fn(item);return item.delta;
}
"""+borrowed.replace('b.delta=2;', 'b.delta=9;').replace('left=null;right=null;',
    'Routine<int32> job=run runEdit(right,update);')
check('join-context',worker.replace('saved.fire();','int32 answer=job.join();if(answer!=2){return 3;}saved.fire();',1))
check('active-context',worker.replace('saved.fire();','saved.fire();int32 answer=job.join();',1),'CLY2201')
check('expired-mutation',capture.replace('b.delta=4;','b=null;saved.state.delta=4;'),'CLY2101')
check('unrelated',capture.replace('b.delta=4;', 'Step extra=new Step();extra.delta=8;extra=null;b.delta=4;').replace(
     'trace!=57 || drops!=2','trace!=857 || drops!=3'))
check('capture-copy-expired',capture.replace('b.delta=4;', 'b=null;'),'CLY2101',copy=True)

# Inspect source-level IR before optimizations can fold away a proof artifact.
for name in ('pair','three','break','combined','capture','transfer','combined-throw'):
    ir=(out/(name+'-implicit.ll')).read_text()
    body=re.search(r'^define internal [^\n]*@k\.result\.read\([^\n]+\n(.*?)^}',ir,re.M|re.S)[1]
    calls=re.findall(r'\bcall [^\n]*?@([^( ]+)',body)
    assert 'drop.Box' in calls and not any(re.search(
        'calloc|realloc|memcpy|retain|refcount|borrow|alias_check',call,re.I) for call in calls),calls
    assert calls.count('malloc')==int(name=='transfer'),(name,calls)
    boxes=body.count('alloca %T.Box')
    if name in ('pair','three','break'):
        assert boxes=={'pair':6,'three':9,'break':4}[name] and body.count('phi i1')==1,(name,boxes)
    else:
        assert re.search(r'call i1 %\w+\(ptr %\w+, ptr %\w+\)',body)
    print('IR',name,boxes,sorted(set(calls)))

def text_section(name):
    return sp.check_output(['objcopy','-O','binary','--only-section=.text',out/name,'/dev/stdout'])
for name in ('capture','owned','imported'):
    assert text_section(name+'-implicit')==text_section(name+'-copy-short'),name
