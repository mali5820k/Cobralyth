#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 Muhammad H. Ali
# SPDX-License-Identifier: MIT
"""Check object identity, destructor order, and exits independently of borrow syntax."""
import hashlib
import re
from pathlib import Path
import subprocess as sp
import sys

compiler, work = (Path(arg).resolve() for arg in sys.argv[1:])
work.mkdir(parents=True, exist_ok=True)
header = """int32 drops=0;
int32 trace=0;
exception Stop { Before, After }
struct Box {
    int32 n;
    void on_free(){trace=trace*10+this.n;drops=drops+1;}
}
"""
styles = [('implicit', 'Box', ''), ('short', 'Box', 'view '), ('full', 'view<Box>', '')]


def test(label, body, error=None, copy=False, flags=()):
    hashes = set()
    for name, kind, prefix in (styles[1:] if copy else styles):
        path = work / (label+'-'+name)
        src = path.with_suffix('.clyth')
        mode = 'copy' if copy else 'share'
        code = body.replace('BIND',kind).replace('FROM ',prefix)
        src.write_text('module-semantics: '+mode+'-by-default\n'+header+code)
        proc = sp.run([compiler,'build',src,*flags,'--emit-llvm',path.with_suffix('.ll'),'-o',path],
                      capture_output=True,text=True)
        path.with_suffix('.log').write_text(proc.stderr+proc.stdout)
        if error:
            assert proc.returncode and error in proc.stderr, (path,proc.stderr)
            continue
        assert not proc.returncode, (path,proc.stderr)
        sp.run([path],check=True,timeout=8)
        native = sp.check_output(['objcopy','-O','binary','--only-section=.text',path,'/dev/stdout'])
        hashes.add(hashlib.sha256(native).hexdigest())
    assert error or len(hashes)==1, (label, hashes)
    print(label, error or hashes.pop(), flush=True)


branch = """
int32 read(bool flag,bool fail) {
    Box outer=new Box(); outer.n=1;
    BIND selected=FROM outer;
    if(flag) {
        Box inner=new Box(); inner.n=2;
        selected=inner;
    }
    if(drops!=0){return 99;}
    BIND saved=FROM selected;
    saved.n=saved.n+3;
    if(fail){raise Stop.After("unwind");}
    return selected.n;
}
int32 main(){
    if(read(false,false)!=4 || drops!=1 || trace!=4){return 1;}
    drops=0; trace=0;
    if(read(true,false)!=5 || drops!=2 || trace!=51){return 2;}
    drops=0; trace=0;
    try {return read(true,true);}catch(Stop.After e){}
    if(drops!=2 || trace!=51){return 3;}
    drops=0; trace=0;
    try {return read(false,true);}catch(Stop.After e){}
    if(drops!=1 || trace!=4){return 4;}
    return 0;
}
"""
test('outer',branch)
test('outer-clear',branch.replace('if(drops!=0)', 'outer=null; if(drops>1)')
     .replace('trace!=51','trace!=15'))
test('copy-inner-expired',branch,'CLY1000',copy=True)
test('sibling',branch.replace('selected=inner;', '''selected=inner;
    } else {
        Box other=new Box(); other.n=1; selected=other;''')
    .replace('drops!=1 || trace!=4','drops!=2 || trace!=41'))
test('nested',branch.replace('selected=inner;', '''selected=inner;
        if(fail){Box deep=new Box();deep.n=3;selected=deep;}''')
    .replace('drops!=2 || trace!=51){return 3;', 'drops!=3 || trace!=621){return 3;'))
test('early',branch.replace('selected=inner;', '''selected=inner;
        if(!fail){inner.n=5;return selected.n;}'''))
test('escape','''view<Box> bad(bool flag){
    Box outer=new Box(); BIND saved=FROM outer;
    if(flag){Box temp=new Box(); saved=temp;}
    return saved;
}
int32 main(){return 0;}''', 'CLY2103')
factory = """
Box make(bool fail){
    Box result=new Box();result.n=2;
    if(fail){raise Stop.Before("factory");}
    return result;
}
int32 refresh(bool fail,bool later){
    Box owner=new Box(); owner.n=1;
    BIND prior=FROM owner;
    try { owner=make(fail); }
    catch(Stop.Before e){
        if(owner.n!=1 || prior.n!=1 || drops!=1 || trace!=2){return 99;}
        prior.n=3;
        return owner.n;
    }
    if(drops!=0 || prior.n!=1 || owner.n!=2){return 98;}
    prior.n=4;
    if(later){raise Stop.After("later");}
    return prior.n*10+owner.n;
}
int32 main(){
    if(refresh(true,false)!=3 || trace!=23 || drops!=2){return 1;}
    drops=0; trace=0;
    if(refresh(false,false)!=42 || trace!=24 || drops!=2){return 2;}
    drops=0; trace=0;
    try {return refresh(false,true);}catch(Stop.After e){}
    if(trace!=24 || drops!=2){return 3;}
    return 0;
}
"""
test('factory',factory)
test('copy-owner-replaced',factory,'CLY2101',copy=True)
test('rethrow',factory.replace('return owner.n;', 'raise Stop.After("again");')
     .replace('if(refresh(true,false)!=3 || trace!=23', 'try {return refresh(true,false);}catch(Stop.After e){} if(trace!=23'))

continued = factory.replace('        return owner.n;', '').replace(
    '    if(drops!=0 || prior.n!=1',
    '''    if(fail){
        if(owner.n!=3 || prior.n!=3 || trace!=2){return 91;}
        return owner.n;
    }
    if(drops!=0 || prior.n!=1''')
test('continued',continued)
test('continued-replace',continued.replace('if(fail){\n        if(owner.n',
     'owner=make(false); if(fail){\n        if(owner.n')
     .replace('owner.n!=3 || prior.n!=3','owner.n!=2 || prior.n!=3')
     .replace('if(drops!=0 || prior.n','if(drops!=1 || prior.n')
     .replace('trace!=23 || drops!=2','trace!=223 || drops!=3')
     .replace('trace!=24 || drops!=2','trace!=224 || drops!=3')
     .replace('return owner.n;', 'return prior.n;'))

both_throws = factory.split('    try { owner=make')[0]+"""
    try { owner=make(fail); raise Stop.Before("after"); }
    catch(Stop.Before e){
        if(prior.n!=1){return 99;}
        if(fail){
            if(owner.n!=1 || trace!=2 || drops!=1){return 98;}
        }else{
            if(owner.n!=2 || drops!=0){return 97;}
        }
        prior.n=3;
        return owner.n;
    }
}
int32 main(){
    if(refresh(true,false)!=3 || trace!=23 || drops!=2){return 1;}
    drops=0; trace=0;
    if(refresh(false,false)!=2 || trace!=23 || drops!=2){return 2;}
    return 0;
}
"""
test('both-throws',both_throws)
test('both-throws-copy',both_throws,'CLY2101',copy=True)
test('two-types',both_throws.replace('raise Stop.Before("after")','raise Stop.After("after")')
     .replace('    catch(Stop.Before e){','''    catch(Stop.After e){
        if(prior.n!=1 || owner.n!=2 || drops!=0){return 96;}
        prior.n=3;return owner.n;
    }
    catch(Stop.Before e){'''))
test('two-locals', """
int32 pair(bool useBoth){
    Box base=new Box();base.n=1;
    BIND a=FROM base; BIND b=FROM base;
    if(useBoth){
        Box left=new Box();left.n=2;
        Box right=new Box();right.n=3;
        a=left;b=right;
    }
    if(drops!=0){return 99;}
    return a.n*10+b.n;
}
int32 main(){
    if(pair(true)!=23 || trace!=321 || drops!=3){return 1;}
    trace=0;drops=0;
    if(pair(false)!=11 || trace!=1 || drops!=1){return 2;}
    return 0;
}
""")

# The callback receives its receiver only for the worker's lexical loan.
# Compile the provider in copy mode and the application in each spelling.
provider = """
void mark(view<Box> box){box.n=7;}
void visit(view<Box> box,void(view<Box>) preserves_backing edit){edit(box);}
clythroutine dispatch(view<Box> box,void(view<Box>) preserves_backing action) -> int32 {
    visit(box,action); return box.n;
}
"""
worker = """
int32 execute(){
    Box box=new Box(); box.n=1;
    BIND other=FROM box;
    Routine<int32> job=run dispatch(other,mark);
    int32 answer=job.join();
    if(answer!=7 || box.n!=7 || other.n!=7){return 1;}
    return 0;
}
int32 main(){
    if(execute()!=0 || trace!=7 || drops!=1){return 2;}
    return 0;
}
"""
test('worker',provider+worker)
scoped = worker.replace('Routine<int32>','if(box.n==1){Routine<int32>').replace(
    'int32 answer=job.join();','}').replace('answer!=7 || ','')
test('worker-scope',provider+scoped)
for label, body in [('worker-throw',worker), ('worker-scope-throw',scoped)]:
    test(label,provider.replace('box.n=7;','box.n=7;raise Stop.After("worker");')+
         body.replace('if(execute()!=0 || trace!=7 || drops!=1){return 2;}',
                      'try {return execute();}catch(Stop.After e){} if(trace!=7 || drops!=1){return 2;}'))
# A throwing join has synchronized the worker too. The handler may
# read its last write and mutate the receiver before the caller drops it.
test('worker-caught',provider.replace('box.n=7;','box.n=7;raise Stop.After("worker");')+
     worker.split('    int32 answer=')[0]+"""
    try {job.join();} catch(Stop.After e){
        if(box.n!=7 || other.n!=7 || drops!=0){return 1;}
        other.n=8;return box.n-8;
    }
    return 4;
}
int32 main(){
    if(execute()!=0 || trace!=8 || drops!=1){return 2;}
    return 0;
}
""")
for label, statement in [('read','int32 v=box.n;'),('write','other.n=8;'),('destroy','box=null;')]:
    test('worker-early-'+label, provider+worker.replace('int32 answer=',statement+'int32 answer='),'CLY2201')
test('worker-indirect',provider+worker.replace('int32 execute()', 'int32 execute(void(view<Box>) preserves_backing fn)')
     .replace('other,mark','other,fn').replace('execute()!=','execute(mark)!='),'named, worker-safe')
test('worker-shared-state',provider.replace('box.n=7;','trace=7;')+worker,'must preserve')
test('stored-callback','struct Record { void(view<Box>) preserves_backing later; } int32 main(){return 0;}',
     'callback field escapes')
test('opaque','extern C void unknown(int32* ptr); int32 main(){return 0;}', 'trusted declaration outside')
header = header.replace('int32 n;', 'int32 n; void markNow(){this.n=7;}')
method = provider.replace('box.n=7;', 'box.markNow();')
test('worker-method',method+worker)
test('worker-observer',method.replace(' preserves_backing','')+worker,'read-only callback')
valid_header = header
header = header.replace('this.n=7;', 'this.n=7; trace=8;')
test('worker-method-state',method+worker,'must preserve')
header = valid_header
# The sender owns no callback. Its method receives the target and invokes
# the operation while the target is live. Destruction order must be 2, 7.
sender = """
struct Sender {
    void fire(view<Box> target,void(view<Box>) preserves_backing action){action(target);}
    void on_free(){trace=trace*10+2; drops=drops+1;}
}
void notify(view<Box> target){target.markNow();}
int32 exercise(){
    Box target=new Box();
    BIND alias=FROM target;
    Sender source=new Sender();
    source.fire(alias,notify);
    source=null;
    if(trace!=2 || alias.n!=7){return 1;}
    return 0;
}
int32 main(){
    if(exercise()!=0 || trace!=27 || drops!=2){return 1;}
    return 0;
}
"""
test('sender',sender)
test('sender-original-cleared',sender.replace('source.fire','target=null; source.fire'))
test('sender-stale',sender.replace('source.fire','source=null; source.fire'),'CLY2103')
test('receiver-stale',sender.replace('source.fire','alias=null; source.fire'),'CLY2103')

src=work/'jobs.clyth'
module=src.with_suffix('.cmod')
src.write_text('module-semantics: copy-by-default\n'+header+method)
sp.run([compiler,'build-module',src,'--name','jobs','-o',module],check=True)
header='import jobs\n'
test('imported-worker',worker,flags=('--module','jobs='+str(module)))
test('imported-worker-copy',worker,copy=True,flags=('--module','jobs='+str(module)))
assert b'__kite_worker_safe' in sp.check_output(['ar','p',module,'interface.clyth'])
source = src.read_text()
src = work/'changed.clyth'
src.write_text(source.replace('this.n=7;', 'this.n=7; trace=7;'))
changed=work/'changed.cmod'
sp.run([compiler,'build-module',src,'--name','jobs','-o',changed],check=True)
test('imported-state',worker,'must preserve',flags=('--module','jobs='+str(changed)))

# The stack cases need only construction, destruction, scalar initialization
# and ordinary exception propagation. Compare all three native texts above.
for label, function in [('outer','read'), ('nested','read'), ('continued','refresh'),
                        ('both-throws','refresh'), ('worker','execute')]:
    ir = (work / (label+'-implicit.ll')).read_text()
    body = re.search(r'^define internal [^\n]*@k\.result\.'+function+r'\([^\n]+\n(.*?)^}',
                     ir, re.M|re.S)
    assert body, label
    calls = set(re.findall(r'\bcall [^\n]*?@([^( ]+)',body[1]))
    assert 'drop.Box' in calls and not any(re.search(
        r'malloc|calloc|realloc|memcpy|retain|refcount|borrow|alias_check', name, re.I) for name in calls), calls
    print('IR', label, sorted(calls))
