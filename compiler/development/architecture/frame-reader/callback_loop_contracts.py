# SPDX-FileCopyrightText: 2026 Muhammad H. Ali
# SPDX-License-Identifier: MIT
"""Carry a pair of aliases over a callback, an owner replacement and a loop edge."""
import hashlib
from borrow_probes import native_text

PROGRAM = """module-semantics: MODE-by-default
import readings
import actions
import forwarding
import final
int32 walk(bool flag,int32 n,int32 path) {
    Slot a=new Slot(); a.value=3; Slot b=new Slot(); b.value=7;
    REF selected=PREFIXa; REF second=PREFIXb;
    Vector<Reading> rows=new Vector<Reading>(); rows.push(new Reading()); rows[0].value=41;
    Vector<Reading> spare=new Vector<Reading>(); spare.push(new Reading());
    int32 i=0; int32 sum=0;
    while(i<n){
        sum=sum+selected.value+second.value;
        if(flag){selected=a; second=a;}else{selected=b; second=b;}
        CALL
        REPLACE
        flag=!flag; i=i+1;
        if(path==1){return sum+selected.value;}
        if(path==2){raise VisitError.Wrapped("committed");}
        if(i==1){continue;} if(i==3){break;}
    }
    return sum+selected.value+second.value;
}
"""
CALL = """try {deliver(rows,spare,before);}
        catch(VisitError.Early e){sum=sum+spare[0].seen;}"""
REPLACE = "if(flag){b=new Slot(); b.value=7;}else{a=new Slot(); a.value=3;}"
def expected(flag, count, path, write=False):
    a,b=3,7
    selected,second=a,b
    total=0
    for _ in range(min(count,3)):
        total+=selected+second+7
        selected=second=a if flag else b
        if write:
            if flag:a=23
            else:b=23
            selected=second=23
        if flag:b=7
        else:a=3
        flag=not flag
        if path==1:return total+selected
        if path==2:return None
    return total+selected+second

def driver(write=False):
    lines=['int32 main(){']
    for n in (0,1,2,6):
        for flag in (True,False):
            for path in (0,1,2):
                result=expected(flag,n,path,write)
                call=f'walk({str(flag).lower()},{n},{path})'
                if result is None:
                    lines.append(f'try {{{call};return 91;}}catch(VisitError.Wrapped e){{if(e.message!="committed"){{return 92;}}}}')
                else:lines.append(f'if({call}!={result}){{return 93;}}')
    return '\n'.join(lines+['return 0;}'])

def qualify_loops(run,compiler,work,args,styles):
    work.mkdir(exist_ok=True)
    output={};text={}
    for style,mode,_,prefix in styles:
        source=PROGRAM.replace('MODE',mode).replace('REF ','view<Slot> ' if style=='full' else 'Slot ').replace('PREFIX',prefix)
        for label,call,replace,error in [
                ('carry',CALL,REPLACE,None),
                ('edit-selected',CALL+' forwardSlot(selected,markSelected);',REPLACE,None),
                ('edit-stale',CALL,REPLACE.replace('b=new Slot(); b.value=7;', 'a=new Slot(); a.value=3;')+' forwardSlot(selected,markSelected);','CLY2101'),
                ('nested', 'int32 j=0;while(j<2){'+CALL+' j=j+1;if(j==1){continue;}break;} sum=sum-7;',REPLACE,None),
                ('invalidate',CALL,REPLACE.replace('b=new Slot(); b.value=7;', 'a=new Slot(); a.value=3;'),'CLY2101'),
                ('replace-before-callback',CALL,REPLACE,None)]:
            body = source.replace('CALL\n        REPLACE','REPLACE\n        CALL') if label=='replace-before-callback' else source
            path=work/(label+'-'+style+'.clyth');path.write_text(body.replace('CALL',call).replace('REPLACE',replace)+driver(label=='edit-selected'))
            exe=path.with_suffix('');r=run(compiler,'build',path,*args,'-o',exe,reject=error)
            if error:
                path.with_suffix('.log').write_text(r.stderr)
            else:
                run(exe);digest=hashlib.sha256(native_text(exe)).hexdigest();assert text.setdefault(label,digest)==digest
            output[label+'/'+style]=error or 24
    return {'cases':output,'native_text':text}
