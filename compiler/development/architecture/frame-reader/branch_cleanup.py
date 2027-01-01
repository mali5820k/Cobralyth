# SPDX-FileCopyrightText: 2026 Muhammad H. Ali
# SPDX-License-Identifier: MIT
"""Exercise each predecessor of an ordinary branch around a conditional release."""
from hashlib import sha256
from pathlib import Path
import re
from borrow_probes import native_text
from managed_exit_contracts import audit_nested
from owned_handler_cleanup import PACKET

def audit_order(run,sdk,ir,units):
    # Watch the actual record addresses and their destructor entries. No test
    # hook is present in the ordinary binary used for the code comparison.
    source=ir.read_text()
    pattern=r'(define internal [^\n]+ @k\.result\.identifyPair\(ptr (%\w+), ptr (%\w+)\) \{\n[^}]*?body:\n)'
    source, matches=re.subn(pattern,r'\1  call void @branch_order_start(ptr \2,ptr \3)\n',source)
    assert matches==1
    drop='define internal void @drop.packets.Packet(ptr %base) {'
    assert source.count(drop)==1
    source=source.replace(drop,drop+'\n  call void @branch_order_drop(ptr %base)')
    main=source.index('@k.result.main() {')
    rest,count=re.subn(r'( = call [^\n]+ @k\.result\.read\([^\n]*\)\n)',r'\1  call void @branch_order_end()\n',source[main:])
    assert count==2
    ll=ir.with_suffix('.order.ll')
    ll.write_text(source[:main]+rest+'\ndeclare void @branch_order_start(ptr,ptr)\ndeclare void @branch_order_drop(ptr)\ndeclare void @branch_order_end()\n')
    exe=ir.with_suffix('.order.audit'); lib=sdk/'lib'
    here=Path(__file__).resolve().parent
    # The separately compiled objects also expose their free calls to the native audit.
    run(sdk/'libexec/zig-c.sh','-Wno-override-module',ll,lib/'platform.o',lib/'standard.o',*units,
        here/'branch-release-audit.c',here/'nested-exit-audit.c',lib/'allocator.o','-Wl,--gc-sections','-o',exe)
    run(exe)


def qualify_branch_cleanup(run, compiler, sdk, work, styles):
    modules = [('packets','packets'), ('visit_packet','visit_packet'), ('observation','implicit-observer')]
    args = [v for n,f in modules for v in ('--module', n+'='+str(work/(f+'.cmod')))]
    objects = [work/(f+'.o') for _,f in modules]
    clear = 'try{if(signal[0].value==41){raise End.Early("early");}}catch(End.Early e){held=null;}'
    visit='try{int32 n=passPacket(signal,visitPacket);}catch(End.Early e){held=null;}'
    throw = 'raise End.Late("after");'
    left = 'if(choose){'+clear+'}'
    other = 'return independent[1];'
    cases=[
        ('compiled-visitor','if(choose){'+visit+'}'+other,(59,59)),
        ('visitor-else-live','if(choose){'+visit+'}else{return cells[1];}'+other,(59,13)),
        ('visitor-expired','if(choose){'+visit+'}return cells[1];','CLY2101'),
        ('visitor-element','READER item=PREFIXsignal[0];if(choose){try{int32 n=passPacket(signal,visitPacket);}catch(End.Early e){held=null;return item.value;}return 85;}else{return item.value;}',(7,41)),
        ('visitor-normal-stale','READER item=PREFIXsignal[0];signal[0].value=5;if(choose){'+visit+'}return item.value;','CLY2101'),
        ('visitor-late-stale','READER item=PREFIXsignal[0];if(choose){try{int32 n=hold(signal,latePacket);}catch(End.Late e){held=null;return item.value;}}return independent[1];','CLY2101'),
        ('pair-joined',left+'else{'+clear.replace('held=null','other=null')+'}return 61;',(61,61)),
        ('pair-early','if(choose){'+clear+'return independent[1];}else{'+clear.replace('held=null','other=null')+'return cells[1];}',(59,13)),
        ('pair-stale-first',left+'else{'+clear.replace('held=null','other=null')+'}return alias.value;','CLY2101'),
        ('pair-stale-second',left+'else{'+clear.replace('held=null','other=null')+'}return independent[1];','CLY2101'),
        ('unrelated',left+other, (59,59)),
        ('no-inner-release','signal[0].value=5;'+left+other,(59,59)),
        ('else-old',left+'else{return cells[1];}'+other,(59,13)),
        ('else-wrapper',left+'else{return captured.packet.points[1];}'+other,(59,13)),
        ('reverse','if(choose){return alias.points[0];}else{'+clear+'}'+other,(11,59)),
        ('early-left','if(choose){'+clear+'return 71;}return cells[1];',(71,13)),
        ('early-right',left+'else{return 17;}'+other,(59,17)),
        ('either-arm',left+'else{'+clear+'}'+other,(59,59)),
        ('second-level','if(choose){if(signal[0].value==41){'+clear+'}}'+other,(59,59)),
        ('else-throws',left+'else{'+throw+'}'+other,(59,83)),
        ('throw-after',left+throw,(83,83)),
        ('fresh',left+'held=new Packet([3,23]);return held.points[1];',(23,23)),
        ('fail-after',left+'signal.push(new Packet([7,19]));'+other,(59,59)),
        ('read-old-owner',left+'return alias.value;','CLY2101'),
        ('read-old-child',left+'return cells[1];','CLY2101'),
        ('read-old-wrapper',left+'return captured.packet.value;','CLY2101'),
        ('old-in-later-catch',left+'try{int32 n=passPacket(signal,visitPacket);}catch(End.Early e){return captured.packet.value;}'+other,'CLY2101'),
        ('else-edits-survivor',left+'else{cells[1]=37;return held.points[1];}'+other,(59,37)),
        ('right-reads-released',left+'else{'+clear+'return cells[1];}'+other,'CLY2101'),
    ]
    outcomes={}; sections={}; audits=0; injected=0; peers=0; ordered=0
    for placement,acquire in (
        ('heap','Vector<Packet> pool=new Vector<Packet>();pool.push(new Packet([11,13]));Packet held=pool.transfer(0);'),
        ('local','Packet held=new Packet([11,13]);')):
        for style,mode,_,prefix in styles:
            base=PACKET.replace('int32 decode(){','bool choose=true;\nint32 decode(){').replace('MODE',mode)
            base=base.replace('PLACEMENT',acquire).replace('NUMBER','41').replace('PREFIX',prefix)
            base=base.replace('RECORD','view<Packet>' if style=='full' else 'Packet')
            base=base.replace('BUFFER','view<Vector<int32>>' if style=='full' else 'Vector<int32>')
            for label,flow,expected in cases:
                path=work/f'branch-cleanup-{placement}-{style}-{label}.clyth'
                # The catch is in the caller. Both invocations exercise the same
                # compiled branch; an unexpected exception or wrong return fails.
                wrapped='int32 read(){try{return decode();}catch(End.Late e){if(e.message=="after"){return 83;}return 87;}}'
                if isinstance(expected,str):
                    main='return decode();'
                else:
                    main=f'choose=true;int32 a=read();choose=false;int32 b=read();if(a!={expected[0]}){{return 95;}}if(b!={expected[1]}){{return 97;}}return 0;'
                if label=='fail-after':
                    wrapped = wrapped.replace('return 87;}}','return 87;}catch(Exception.RuntimeException.NativeFailure e){emitByte(70);return 59;}}')
                flow=flow.replace('READER','view<Packet>' if style=='full' else 'Packet').replace('PREFIX',prefix)
                if label.startswith('pair-'):
                    wrapped='int32 identifyPair(view<Packet> first,view<Packet> second){return first.value+second.value;}\nint32 observePeer(view<Packet> p,view<Vector<int32>> v){return p.value+v[1];}\n'+wrapped
                    flow='if(identifyPair(alias,other)!=0){return 94;}if(observePeer(other,independent)!=59){return 94;}'+flow
                path.write_text(base.replace('FLOW',flow).replace('int32 main(){',wrapped+'\nint32 main(){').replace('MAIN',main))
                exe=path.with_suffix(''); ir=path.with_suffix('.ll')
                result=run(compiler,'build',path,*args,'--emit-llvm',ir,'-o',exe,reject=expected if isinstance(expected,str) else None)
                outcomes[f'{placement}/{style}/{label}']=expected if isinstance(expected,str) else list(expected)
                if isinstance(expected,str):
                    assert any(s in result.stderr for s in ('Backing lifetime ended here','This operation can end the backing lifetime'))
                    path.with_suffix('.log').write_text(result.stderr)
                    continue
                run(exe)
                h=sha256(native_text(exe)).hexdigest()
                assert sections.setdefault(placement+'/'+label,h)==h
                audit_nested(run,sdk,ir,objects,entry='read',calls=2,owned_packet=True)
                audits+=2
                if label.startswith('pair-'):
                    audit_nested(run,sdk,ir,objects,entry='read',calls=2,owned_packet=True,observer='observePeer')
                    audit_order(run,sdk,ir,objects)
                    peers+=2
                    ordered+=2
                if label=='fail-after':
                    audit_nested(run,sdk,ir,objects,entry='read',calls=2,owned_packet=True,fail_packet=True)
                    injected+=2
    return {'cases':outcomes,'text':sections,'audited_lifetimes':audits,'injected_exits':injected,'peer_lifetimes':peers,'ordered_pairs':ordered,
            'batches':qualify_branch_batches(run,compiler,sdk,work,styles,args,objects)}


def qualify_branch_batches(run,compiler,sdk,work,styles,args,objects):
    """The same nested handler releases an iteration-local owner inside one arm."""
    cases=[
        ('zero',0,'','independent[1]',0,0),
        ('one',1,'','independent[1]',59,1),
        ('three',3,'','independent[1]',190,3),
        ('continue',3,'continue;','independent[1]',72,3),
        ('break',3,'break;','independent[1]',0,1),
        ('return',3,'return 77;','independent[1]',77,1),
        ('unwind',3,'raise End.Late("batch");','independent[1]',83,1),
        ('handler-field',3,'score=score+saved.packet.value;continue;','independent[1]',86,3),
        ('stale',3,'','cells[1]','CLY2101',None),
        ('field-stale',3,'','saved.packet.value','CLY2101',None),
    ]
    preamble,setup=PACKET.split('int32 decode(){')
    setup=setup.split('    FLOW')[0].replace('NUMBER;','41;if(i%2==0){signal[0].value=5;}')
    preamble+='int32 noticeSignal(view<Packet> p,view<Vector<int32>> buf){return p.value+buf[0];}\n'
    flow='if(i%2==1){try{int32 n=passPacket(signal,visitPacket);}catch(End.Early e){held=null;ACTION}}else{score=score+cells[1];}score=score+LAST;'
    outcomes={};code={}; audits=0;lifetimes=0
    for layout,placement in [('heap','Vector<Packet> pool=new Vector<Packet>();pool.push(new Packet([11,13]));Packet held=pool.transfer(0);'),('local','Packet held=new Packet([11,13]);')]:
        for style,mode,_,prefix in styles:
            row='view<Packet>' if style=='full' else 'Packet'
            cells='view<Vector<int32>>' if style=='full' else 'Vector<int32>'
            declarations=setup.replace('PLACEMENT',placement).replace('PREFIX',prefix).replace('RECORD',row).replace('BUFFER',cells)
            for label,limit,action,access,want,count in cases:
                text=preamble.replace('MODE',mode)+f'int32 decode(){{try{{int32 score=0;int32 i=0;while(i<{limit}){{i=i+1;'
                text+=declarations+'if(noticeSignal(signal[0],signal[0].points)<0){return 90;}'
                if 'saved.packet' in action+access:
                    text+=f'{row} observed={prefix}signal[0];PacketRef box=new PacketRef(observed);PacketRef saved=box.deepCopy();'
                text+=flow.replace('ACTION',action).replace('LAST',access)+'}return score;}catch(End.Late e){if(e.message=="batch"){return 83;}return 87;}}\n'
                path=work/f'branch-loop-{layout}-{style}-{label}.clyth'
                path.write_text(text+f'int32 main(){{return decode()-{want if isinstance(want,int) else 0};}}')
                ir=path.with_suffix('.ll'); exe=path.with_suffix('')
                r=run(compiler,'build',path,*args,'--emit-llvm',ir,'-o',exe,reject=None if count is not None else want)
                outcomes[f'{layout}/{style}/{label}']=want
                if count is None:
                    assert any(s in r.stderr for s in ('Backing lifetime ended here','This operation can end the backing lifetime'))
                    path.with_suffix('.log').write_text(r.stderr)
                    continue
                run(exe)
                h=sha256(native_text(exe)).hexdigest()
                assert code.setdefault(layout+'/'+label,h)==h
                audit_nested(run,sdk,ir,objects,owned_packet=True,batch=count)
                audit_nested(run,sdk,ir,objects,observer='noticeSignal',batch=count)
                audits+=2
                lifetimes+=2*count
    return {'cases':outcomes,'text':code,'audited_runs':audits,'record_lifetimes':lifetimes}
