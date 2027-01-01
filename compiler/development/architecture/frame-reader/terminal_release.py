# SPDX-FileCopyrightText: 2026 Muhammad H. Ali
# SPDX-License-Identifier: MIT
"""Check release before a nested handler returns a scalar to its caller."""
from hashlib import sha256
from borrow_probes import native_text
from managed_exit_contracts import audit_nested

def qualify_terminal_release(run,compiler,sdk,work,styles):
    types=work/'packets.cmod';obj=work/'packets.o'
    template="""module-semantics: MODE-by-default
import packets
int32 route=0;
int32 hookDrops=0;
struct Hook { int32 value; void on_free(){hookDrops=hookDrops+1;} }
Packet make(){return new Packet([11,13]);}
int32 observe(view<Packet> row,view<Vector<int32>> data){return row.value+data[0];}
int32 decode(){
    Packet held=PLACE;TYPE alias=PREFIXheld;BUF cells=PREFIXalias.points;
    if(observe(alias,cells)!=11){return 97;}
    try{
        if(route==1){raise End.Late("outside");}
        try{INNER} PRIOR catch(End.Early e){held=null;AFTER}
        NORMAL
    }catch(End.Late e){return cells[0];}
    catch(Exception.RuntimeException.NativeFailure e){if(cells[0]!=11){return 96;}emitByte(70);return 8;}
}
int32 main(){route=0;int32 a=decode();route=1;int32 b=decode();route=2;int32 c=decode();route=3;int32 d=decode();if(a!=A || b!=11 || c!=8 || d!=D){return 95;}return 0;}
"""
    branch='if(route==2){raise End.Early("stop");}'
    cases=[
        ('direct',branch,'','return 8;','return cells[1];',13,13,None),
        ('direct-equivalent',branch,'','return 8;','return 8;',8,8,None),
        ('negative-literal',branch,'','','return -3;',-3,-3,None),
        ('following',branch,'','','return 8;',8,8,None),
        ('always','raise End.Early("stop");','','','return 8;',8,8,None),
        ('previous-catch',branch+'if(route==0){raise End.Late("inside");}','catch(End.Late e){held.value=17;}',
            '','return 8;',8,8,None),
        ('allocation', 'if(route==3){Vector<Packet> store=new Vector<Packet>();store.push(new Packet([23,29]));}'+branch,
            '','','return 8;',8,8,None),
        ('new-hook',branch,'','return 8;','return 13;',13,13,None),
        ('new-hook-stale',branch,'','return cells[0];','return 13;',0,0,'CLY2101'),
        ('fallthrough-read',branch,'','','return cells[1];',0,0,'CLY2101'),
        ('destructive-throw',branch,'','raise End.Late("after");','return 13;',0,0,'CLY2101'),
        ('released-read',branch,'','return cells[0];','return 13;',0,0,'CLY2101'),
        ('intervening-call',branch,'','','int32 n=observe(alias,cells);return 8;',0,0,'CLY2101')
    ]
    observations={};sections={};audits=0;failures=0
    for layout,acquisition in [('stack','new Packet([11,13])'),('heap','make()')]:
        for style,mode,_,prefix in styles:
            for label,inner,prior,after,normal,a,d,refusal in cases:
                source=template.replace('MODE',mode).replace('PLACE',acquisition).replace('TYPE','view<Packet>' if style=='full' else 'Packet').replace('BUF','view<Vector<int32>>' if style=='full' else 'Vector<int32>').replace('PREFIX',prefix)
                source=source.replace('INNER',inner).replace('PRIOR',prior).replace('AFTER',after).replace('NORMAL',normal).replace('a!=A','a!='+str(a)).replace('d!=D','d!='+str(d))
                middle=-3 if label=='negative-literal' else 8
                source=source.replace('c!=8','c!='+str(middle))
                if label.startswith('new-hook'):
                    source=source.replace('e){held=null;', 'e){Hook local=new Hook();held=null;')
                    # The hook belongs to the handler's own local, not to the
                    # released outer packet. Check its exact exit as well as
                    # the packet, descriptor and buffer audited below.
                    source=source.replace('route=2;int32 c=decode();route=3;',
                        'if(hookDrops!=0){return 91;}route=2;int32 c=decode();'
                        'if(hookDrops!=1){return 92;}route=3;')
                    source=source.replace('if(a!=', 'if(hookDrops!=1){return 93;}if(a!=')
                path=work/f'outer-return-{layout}-{style}-{label}.clyth';path.write_text(source)
                ir=path.with_suffix('.ll');exe=path.with_suffix('')
                result=run(compiler,'build',path,'--module','packets='+str(types),'--emit-llvm',ir,'-o',exe,reject=refusal)
                observations[f'{layout}/{style}/{label}']=refusal or [a,11,middle,d]
                if refusal:
                    path.with_suffix('.log').write_text(result.stderr)
                    continue
                assert run(exe).stdout in (b'','')
                h=sha256(native_text(exe)).hexdigest();assert sections.setdefault(layout+'/'+label,h)==h
                audit_nested(run,sdk,ir,[obj],owned_packet=True,calls=4)
                audits+=4
                if label=='allocation':
                    audit_nested(run,sdk,ir,[obj],owned_packet=True,fail_packet=True,calls=4,
                                 failure_after_observer=True,expected_failures=1)
                    failures+=1
    for layout in ('stack','heap'):
        assert sections[layout+'/direct-equivalent']==sections[layout+'/following']
    return {'cases':observations,'audited_lifetimes':audits,'additional_failed_allocations':failures,'text':sections,
            'simple_returns':qualify_simple_returns(run,compiler,sdk,work,styles,types,obj)}


def qualify_simple_returns(run,compiler,sdk,work,styles,types,obj):
    outcomes={};code={}; audits=0
    for result,literal in (('bool','true'),('bool','false'),('void','')):
        label=literal or 'void'
        for spelling in ('direct','following'):
            for style,mode,_,prefix in styles:
                packet='view<Packet>' if style=='full' else 'Packet'
                vector='view<Vector<int32>>' if style=='full' else 'Vector<int32>'
                summary='return '+literal+';' if literal else 'return;'
                verdict=('return cells[0]==11;' if literal=='true' else 'return cells[0]!=11;') if literal else 'outcome=cells[0];return;'
                source=f"""module-semantics: {mode}-by-default
import packets
int32 route=0;int32 outcome=0;
Packet make(){{return new Packet([11,13]);}}
int32 observe(view<Packet> row,view<Vector<int32>> data){{return row.value+data[0];}}
{result} finish(){{
    Packet held=make();{packet} alias={prefix}held;{vector} cells={prefix}alias.points;
    if(observe(alias,cells)!=11){{raise End.Late("bad initial value");}}
    try{{if(route==1){{raise End.Late("outer");}}
        try{{if(route==2){{raise End.Early("inner");}}}}catch(End.Early e){{held=null;DIRECT}}AFTER
    }}catch(End.Late e){{HANDLER}}
}}
"""
                source=source.replace('DIRECT',summary if spelling=='direct' else '').replace('AFTER',summary).replace('HANDLER',verdict)
                if literal: source+='int32 decode(){bool done=finish();if(done=='+literal+'){return 8;}return 91;}\n'
                else: source+='int32 decode(){outcome=0;finish();if(route==1 && outcome!=11){return 91;}return 8;}\n'
                source+='int32 main(){route=0;int32 a=decode();route=1;int32 b=decode();route=2;int32 c=decode();if(a!=8 || b!=8 || c!=8){return 95;}return 0;}'
                path=work/f'return-{label}-{spelling}-{style}.clyth';path.write_text(source);ir=path.with_suffix('.ll');exe=path.with_suffix('')
                run(compiler,'build',path,'--module','packets='+str(types),'--emit-llvm',ir,'-o',exe)
                run(exe)
                audit_nested(run,sdk,ir,[obj],owned_packet=True,calls=3,owner_function="finish")
                audits+=3
                h=sha256(native_text(exe)).hexdigest()
                assert code.setdefault(label,h)==h
                outcomes[f'{label}/{spelling}/{style}']=[8,8,8]
    return {'cases':outcomes,'cleanup_audits':audits,'text':code}
