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
styles=[('implicit','Box link=base;'),('short','Box link=view base;'),('full','view<Box> link=base;')]

def check(label, program, error=None, *, copy=False, flags=()):
    hashes=set()
    for style, binding in (styles[1:] if copy else styles):
        p=out/(label+'-'+style)
        src=p.with_suffix('.clyth')
        mode='copy' if copy else 'share'
        assert 'BIND' in program
        src.write_text('module-semantics: '+mode+'-by-default\n'+program.replace('BIND',binding))
        result=sp.run([cc,'build',src,*flags,'--emit-llvm',p.with_suffix('.ll'),'-o',p],capture_output=True,text=True)
        p.with_suffix('.log').write_text(result.stderr+result.stdout)
        if error:
            assert result.returncode and error in result.stderr,(p,result.stderr)
            continue
        assert not result.returncode,(p,result.stderr)
        sp.run([p],timeout=6,check=True)
        native=sp.check_output(['objcopy','-O','binary','--only-section=.text',p,'/dev/stdout'])
        hashes.add(hashlib.sha256(native).hexdigest())
    assert error or len(hashes)==1,(label,hashes)
    print(label,error or hashes.pop(),flush=True)

box="""
int32 trace=0;
int32 drops=0;
exception Stop { Before, After }
struct Box {
    int32 n;
    void on_free(){trace=10*trace+this.n;drops=drops+1;}
}
"""
def loop(body, checks, header=box):
    main='int32 main(){\n'
    for idx,(count,answer,trace) in enumerate(checks,1):
        main+='    trace=0;drops=0;\n'
        if isinstance(answer,int):
            main+=f'    if(read({count})!={answer}){{return {idx};}}\n'
        else:
            main+=f'    try {{read({count});return {idx};}}catch(Stop.{answer} e){{}}\n'
        main+=f'    if(trace!={trace} || drops!={len(str(trace))}){{return {idx+20};}}\n'
    return header+"""
int32 read(int32 n){
    Box base=new Box();base.n=1;
    BIND
    int32 i=0;
    while(i<n){
        i=i+1;
        BODY
    }
    return link.n;
}
""".replace('BODY',body)+main+'    return 0;\n}\n'

step='Box temp=new Box();temp.n=link.n+1;'
commit='link=temp;'
basic=[(0,1,1),(1,2,21),(3,4,2341)]
check('break',loop(step+commit+'break;',[(0,1,1),(3,2,21)]))
check('rotate',loop(step+commit,basic))
check('continue',loop(step+commit+'continue;',basic))
check('skip',loop(step+'if(i==2){continue;}'+commit,[(1,2,21),(3,3,3231)]))
check('stop',loop(step+'if(i==3){break;}'+commit,[(4,3,2431)]))
check('early',loop(step+'if(i==3){return link.n;}'+commit,[(4,3,2431)]))
check('throw',loop(step+'if(i==3){raise Stop.After("body");}'+commit,[(4,'After',2431)]))
ctor=box.replace('int32 n;', '''int32 n;
    constructor(int32 v){this.n=v;if(v==4){raise Stop.Before("construct");}}''')
check('construction',loop('Box temp=new Box(link.n+1);'+commit,
      [(0,1,1),(2,3,231),(4,'Before',231)],ctor).replace('new Box();','new Box(1);'))
check('copy-scope',loop(step+commit+'break;',basic),'CLY1000',copy=True)
check('escape',loop(step+commit,basic).replace('int32 read','view<Box> read').replace(
    'return link.n;', 'return link;').split('int32 main()')[0]+'int32 main(){return 0;}','CLY2103')
check('retired',loop(step+commit,basic).replace('    return link.n;', '    base=null;return link.n;'),'CLY2101')

event="""
struct Event {
    view<Box> receiver;
    void(view<Box>) preserves_backing fire;
    constructor(view<Box> target,void(view<Box>) preserves_backing action){
        this.receiver=target;
        this.fire=action;
    }
}
"""
mark='void mark(view<Box> value){value.n=7;}\n'
exercise="""
int32 read(){
    Box base=new Box();base.n=1;
    BIND
    Event saved=new Event(link,mark);
    link=null;
    saved.fire();
    return base.n;
}
int32 main(){
    if(read()!=7 || trace!=7 || drops!=1){return 1;}
    return 0;
}
"""
paired=box+event+mark+exercise
check('stored',paired)
check('stored-copy',paired,copy=True)
check('rebound',paired.replace('link=null;', 'Box next=new Box();next.n=2;link=next;').replace(
      'return base.n;', 'if(link.n!=2){return 0;}return base.n;').replace('trace!=7 || drops!=1','trace!=27 || drops!=2'))
check('call-twice',paired.replace('value.n=7;', 'value.n=value.n+3;').replace('saved.fire();','saved.fire();saved.fire();'))
check('remove',paired.replace('saved.fire();','saved.fire();saved=null;base.n=8;').replace('!=7','!=8'))
throwing=paired.replace('value.n=7;', 'value.n=7;raise Stop.After("call");')
check('unwind-callback',throwing.replace('if(read()!=7 || trace!=7 || drops!=1){return 1;}',
      'try {read();return 1;}catch(Stop.After e){} if(trace!=7 || drops!=1){return 2;}'))
check('catch-callback',throwing.replace('saved.fire();','try {saved.fire();return 2;}catch(Stop.After e){}'))
for name,action,err in [
    ('expired','base=null;','CLY2101'),('replace','base=new Box();','CLY2101'),
    ('unsubscribe','saved=null;','CLY2103'),('split','saved.receiver=base;','cannot be rebound by field'),
    ('overwrite','saved.fire=mark;','cannot be rebound by field')]:
    check(name,paired.replace('saved.fire();',action+'saved.fire();'),err)
check('readonly',paired.replace('preserves_backing',''),'read-only callback')
check('escape-callback',paired.replace('int32 read()', 'Event read()').replace('return base.n;', 'return saved;').split(
      'int32 main')[0]+'int32 main(){return 0;}','CLY2103')
check('retain-parameter',box+event+"""
void hold(view<Box> target,void(view<Box>) preserves_backing cb){
    Event saved=new Event(target,cb);
}
"""+mark+exercise,'stored callback needs a verified named function')
src=out/'events.clyth'
module=src.with_suffix('.cmod')
src.write_text('module-semantics: copy-by-default\n'+box+event+"""
int32 observed(){return trace;}
int32 released(){return drops;}
void deliver(view<Event> e){e.fire();}
""")
sp.run([cc,'build-module',src,'--name','events','-o',module],check=True)
client='import events\n'+mark+exercise.replace('saved.fire();','deliver(saved);').replace(
    'trace!=7 || drops!=1','observed()!=7 || released()!=1')
flags=('--module','events='+str(module))
check('imported',client,flags=flags)
check('imported-copy',client,flags=flags,copy=True)
check('imported-expired',client.replace('deliver(saved);','base=null;deliver(saved);'),'CLY2101',flags=flags)
factory=box+event+mark+"""
Event bind(view<Box> b){return new Event(b,mark);}
"""+exercise.replace('new Event(link,mark)','bind(link)')
check('bound-return',factory)
check('bound-expired',factory.replace('saved.fire();','base=null;saved.fire();'),'CLY2101')
check('bound-escape',box+event+mark+"""
Event invalid(){Box base=new Box();BIND return new Event(link,mark);}
int32 main(){return 0;}
""",'CLY2103')
# The routine borrows the very same receiver exclusively. A stored call
# cannot bypass its join, even though it has no explicit argument.
worker=box+event+mark+"""
clythroutine dispatch(view<Box> box,void(view<Box>) preserves_backing action) -> int32 {
    action(box);return box.n;
}
"""+exercise.replace('link=null;', 'Routine<int32> job=run dispatch(link,mark);')
check('worker-live',worker.replace('saved.fire();','saved.fire();int32 answer=job.join();'),'CLY2201')
check('worker-done',worker.replace('saved.fire();','int32 answer=job.join();if(answer!=7){return 2;}base.n=2;saved.fire();'))
for label,tail,expected in [('combined','',[(0,7,7),(1,7,71),(3,7,2371)]),
                            ('combined-break','break;',[(0,7,7),(3,7,71)])]:
    both=loop(step+commit+tail,expected,box+event+mark).replace(
        '    return link.n;', '    Event saved=new Event(link,mark);saved.fire();return link.n;')
    check(label,both)
    check(label+'-ended',both.replace('saved.fire();','saved=null;saved.fire();'),'CLY2103')

# Clearing a name leaves a live lexical alias. The stored pair alone
# cannot extend a dead owner, which the expired case above enforces.
check('alias-kept',paired.replace('link=null;', 'base=null;').replace('return base.n;', 'return link.n;'))
check('break-skipped',loop(step+'if(i==1){continue;}'+commit+'break;',
      [(0,1,1),(1,1,21),(2,2,221)]))
check('loop-unwind',loop(step+commit,[(0,'After',7),(1,'After',71),(3,'After',2371)],
      box+event+mark.replace('value.n=7;', 'value.n=7;raise Stop.After("call");')).replace(
      '    return link.n;', '    Event saved=new Event(link,mark);saved.fire();return link.n;'))
check('stale-delivery',paired.replace('int32 read()', 'void deliver(view<Event> e){e.fire();}\nint32 read()').replace(
     'saved.fire();','base=null;deliver(saved);'),'CLY2101')
check('bad-body',paired.replace('value.n=7;','value.n=7;trace=8;'),'must preserve')

# Check the unoptimized bodies too. A selected address and branch-dependent
# destructor are ordinary control flow. Neither requires runtime borrow tests.
for name in ('break','rotate','skip','construction','stored','combined','unwind-callback'):
    ir=(out/(name+'-implicit.ll')).read_text()
    body=re.search(r'^define internal [^\n]*@k\.result\.read\([^\n]+\n(.*?)^}',ir,re.M|re.S)[1]
    calls=set(re.findall(r'\bcall [^\n]*?@([^( ]+)',body))
    assert 'drop.Box' in calls and not any(re.search(
        'malloc|calloc|realloc|memcpy|retain|refcount|borrow|alias_check',call,re.I) for call in calls),calls
    slots=body.count('alloca %T.Box')
    if name in ('rotate','combined','skip','construction'): assert slots==3,(name,slots)
    if name=='break': assert slots==2
    if name in ('stored','combined'): assert 'call i1 %' in body
    print('IR',name,slots,sorted(calls))

for direct,control in [('stored','stored-copy'), ('imported','imported-copy')]:
    def native_text(name):
        return sp.check_output(['objcopy','-O','binary','--only-section=.text',out/name,'/dev/stdout'])
    assert native_text(direct+'-implicit')==native_text(control+'-short'),direct
