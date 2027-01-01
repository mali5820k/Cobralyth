# SPDX-FileCopyrightText: 2026 Muhammad H. Ali
# SPDX-License-Identifier: MIT
"""Check mutation of owned records through mixed, separately compiled visitor arguments."""
import hashlib
from pathlib import Path
import re
import subprocess
from borrow_probes import native_text

HERE = Path(__file__).resolve().parent
TYPES = """struct Packet {
    int32 value; Vector<int32> points;
    constructor(Vector<int32> cells) { this.points=cells.transfer(); }
}
struct Stamp { int32 marker; }
struct PacketRef : Protocols(Copyable<PacketRef>) {
    view<Packet> packet;
    constructor(view<Packet> source) { this.packet=source; }
    PacketRef deepCopy() { return new PacketRef(this.packet); }
}
view<Packet> firstPacket(view<Vector<Packet>> packets) { return packets[0]; }
exception End { Early, Late }
"""
P = "view<Vector<Packet>>"
S = "view<Vector<Stamp>>"
F = f"void(may_clear {P},{S}) preserves_on(End.Early)"
LIB = f"""import packets
void handle({P} ps,{S} ss,{F} cb) {{ cb(ps,ss); }}
void edit({P} ps,{S} ss) {{
    ps[0].value=7; if(ss[0].marker==41){{raise End.Early("before");}} ps.clear();
}}
void late({P} ps,{S} ss) {{ ps.clear(); raise End.Late("after"); }}
"""
BRIDGE = f"""import packets
import visit
void swapped({S} stamps,{P} packets,{F} cb) {{ handle(packets,stamps,cb); }}
"""
BODY = """module-semantics: MODE-by-default
import packets
import visit
import bridge
int32 observe(view<Packet> p,view<Vector<int32>> cells) { return p.value+cells[0]; }
int32 decode() {
    Vector<Packet> packets=new Vector<Packet>(); packets.push(new Packet([11,13]));
    Vector<Stamp> stamps=new Vector<Stamp>(); stamps.push(new Stamp()); stamps[0].marker=41;
    BIND_OWNER BIND_FIRST BIND_POINTS
    if (observe(first,points)!=11){return 90;}
    BODY
}
int32 main(){return decode()-VALUE;}
"""
CASES = {
    "index-new": ("Vector<int32> fresh=[17,19];packets[0]=new Packet(fresh);return packets[0].points[1];",19),
    "index-stale": ("Vector<int32> fresh=[17,19];packets[0]=new Packet(fresh);return first.value;","CLY2101"),
    "index-child-stale": ("Vector<int32> fresh=[17,19];packets[0]=new Packet(fresh);return points[0];","CLY2101"),
    "index-neighbour": ("packets.push(new Packet([2,3])); Vector<int32> fresh=[17,19];packets[1]=new Packet(fresh);return points[0]+packets[1].points[1];",30),
    "copied-wrapper":  ('PacketRef box=new PacketRef(first); PacketRef saved=box.deepCopy(); PICK; extracted.value=17; return packets[0].value+points[1];',30),
    "wrapper-clear": ('PacketRef box=new PacketRef(first); PacketRef saved=box.deepCopy(); PICK; stamps[0].marker=0; swapped(stamps,alias,edit); return extracted.value;','CLY2101'),
    "returned-view": ('FIRSTCALL; fromCall.value=19; return first.value+points[1];',32),
    "returned-clear": ('FIRSTCALL; stamps[0].marker=0; swapped(stamps,alias,edit); return fromCall.value;','CLY2101'),
    "early": ('try { swapped(stamps,alias,edit); return 99; } catch(End.Early e){return first.value+points[0]+points[1];}',31),
    "clear": ('stamps[0].marker=0; swapped(stamps,alias,edit); return packets.size()+alias.size()+stamps[0].marker;',0),
    "normal-old-record": ('stamps[0].marker=0; swapped(stamps,alias,edit); return first.value;','CLY2101'),
    "normal-old-child": ('stamps[0].marker=0; swapped(stamps,alias,edit); return points[0];','CLY2101'),
    "late-old-child": ('try {swapped(stamps,alias,late);return 99;}catch(End.Late e){return points[0];}','CLY2101'),
    "late-cleanup": ('try {swapped(stamps,alias,late);return 99;}catch(End.Late e){return alias.size()+stamps[0].marker;}',41),
    "grow": ('int32 i=0; while(i<33){alias.push(new Packet([2,3]));i=i+1;} first.value=9;return points[0]+packets[0].value;',20),
}
def audit_nested(run,sdk,ir,objs,entry="decode",calls=1,wrapper=False,fail_packet=False,owned_packet=False,packet_type="packets.Packet",batch=None,observer="observe",failure_after_observer=False,expected_failures=None,owner_function="decode"):
    """Observe the owned buffer, its descriptor and the containing record in order."""
    llvm=ir.read_text()
    llvm,count=re.subn(r'(define internal [^\n]+ @k\.result\.'+re.escape(observer)+r'\(ptr (%\w+), ptr (%\w+)\) \{\n[^}]*?body:\n)',
                       r'\1  call void @watch_nested(ptr \2, ptr \3)\n',llvm)
    assert count==1
    if owned_packet:
        function=re.search(r'^define internal [^\n]* @k\.(?:result|status)\.'+re.escape(owner_function)+r'\(\) \{\n(.*?)\n\}',llvm,re.M|re.S)
        assert function,owner_function
        decode=function.group(1)
        argument=re.search(r'= call [^\n]+ @k\.result\.'+re.escape(observer)+r'\(ptr (%\w+)',decode)[1]
        heap=int(not re.search(re.escape(argument)+r' = alloca %T\.'+re.escape(packet_type)+r'\b',decode))
        llvm,count=re.subn(r'call void @watch_nested\(ptr (%\w+), ptr (%\w+)\)',
                           rf'call void @watch_owned_packet(ptr \1,ptr \2,i32 {heap})',llvm)
        assert count==1
        mark='define internal void @drop.'+packet_type+'(ptr %base) {'
        assert llvm.count(mark)==1
        llvm=llvm.replace(mark,mark+'\n  call void @watch_packet_drop(ptr %base)')
        llvm+='\ndeclare void @watch_owned_packet(ptr,ptr,i32)\ndeclare void @watch_packet_drop(ptr)\n'
    if wrapper:
        decode=llvm.split('@k.result.decode() {',1)[1].split('\n}',1)[0]
        # Identify the real allocation for each watched wrapper. The copy hook
        # can use a stack slot. Removing an object from a vector can yield a heap address.
        for index,name in enumerate(("identify","identifySecond")):
            match=re.search(r"= call [^\n]+ @k\.result\."+name+r"\(ptr (%\w+)\)",decode)
            if not match:
                assert index==1
                continue
            heap=int(not re.search(re.escape(match[1])+r" = alloca %T\.packets\.PacketRef",decode))
            marker=r"(define internal [^\n]+ @k\.result\."+name+r"\(ptr (%\w+)\) \{\n[^}]*?body:\n)"
            llvm,count=re.subn(marker,rf"\1  call void @watch_wrapper(ptr \2,i32 {heap},i32 {index})\n",llvm)
            assert count==1
        llvm,count=re.subn(r'(  call void @drop\.packets\.PacketRef\(ptr (%\w+)\))',
                           r'  call void @watch_wrapper_drop(ptr \2)\n\1',llvm)
        assert count
        llvm+='\ndeclare void @watch_wrapper(ptr,i32,i32)\ndeclare void @watch_wrapper_drop(ptr)\n'
    if fail_packet:
        # Select the later Packet allocation by type and by its position in decode.
        # The first creates the packet that is already being watched at the join.
        begin=llvm.index('@k.result.decode() {')
        end=llvm.index('\n}',begin)
        body=llvm[begin:end]
        joined=(body.index('@k.result.'+observer+'(') if failure_after_observer else body.index(' = phi ptr '))
        constructed=re.findall(r'call i1 @construct\.packets\.Packet\(ptr (%o\d+), ptr (%o\d+)\)',body[joined:])
        assert len(constructed)==1, constructed
        parent,child=constructed[0]
        allocate=rf'({parent} = call ptr )@malloc\((i64 ptrtoint \(ptr getelementptr \(%T\.packets\.Packet, ptr null, i32 1\) to i64\))\)'
        body,count=re.subn(allocate,rf'\1@nested_decline(\2,ptr {child})',body)
        assert count==1
        llvm=llvm[:begin]+body+llvm[end:]+'\ndeclare ptr @nested_decline(i64,ptr)\n'
    main=llvm.index('@k.result.main() {')
    tail,count=re.subn(rf'( = call [^\n]+ @k\.result\.{re.escape(entry)}\([^\n]*\)\n)',r'\1  call void @nested_done()\n',llvm[main:]);assert count==calls
    llvm=llvm[:main]+tail
    aud=ir.with_suffix('.audit.ll');aud.write_text(llvm.replace('@free(', '@nested_free(')+'\ndeclare void @watch_nested(ptr,ptr)\ndeclare void @nested_done()\n')
    if batch is not None:
        observed=aud.read_text()
        if owned_packet: observed=observed.replace('@watch_owned_packet(', '@watch_next_packet(')
        else: observed=observed.replace('@watch_nested(', '@watch_next_heap(')
        assert '  call void @nested_done()' in observed
        observed=observed.replace('  call void @nested_done()',f'  call void @nested_batch_done(i32 {batch})')
        aud.write_text(observed+'\ndeclare void @nested_batch_done(i32)\n')
    lib=sdk/'lib';binfile=ir.with_suffix('.audit')
    run(sdk/'libexec/zig-c.sh','-Wno-override-module',aud,lib/'platform.o',lib/'standard.o',*objs,HERE/'nested-exit-audit.c',lib/'allocator.o','-Wl,--gc-sections','-o',binfile)
    observed=run(binfile)
    if fail_packet:
        failures=calls if expected_failures is None else expected_failures
        assert observed.stdout in (b'F'*failures,'F'*failures), observed.stdout
    return observed

def qualify_managed(run, compiler, sdk, work, styles):
    work.mkdir(exist_ok=True)
    args, objs = [], []
    for name,source in [('packets',TYPES),('visit',LIB),('bridge',BRIDGE)]:
        p=work/(name+'.clyth');p.write_text(source);archive=p.with_suffix('.cmod')
        run(compiler,'build-module',p,'--name',name,*args,'-o',archive)
        args+=['--module',name+'='+str(archive)]
        o=p.with_suffix('.o');o.write_bytes(subprocess.check_output(['ar','p',archive,'unit.o']))
        run('objcopy','--redefine-sym','free=nested_free',o);objs.append(o)
    results={};text={}
    for style,mode,unused,prefix in styles:
        program=BODY.replace('MODE',mode)
        for placeholder,kind,var,rhs in [('OWNER','Vector<Packet>','alias','packets'),('FIRST','Packet','first','alias[0]'),('POINTS','Vector<int32>','points','first.points')]:
            declared=f'view<{kind}>' if style=='full' else kind
            program=program.replace('BIND_'+placeholder,f'{declared} {var}={prefix}{rhs};')
        for case,(body,expected) in CASES.items():
            p=work/(case+'-'+style+'.clyth');exe=p.with_suffix('');ir=p.with_suffix('.ll')
            decl="view<Packet>" if style=="full" else "Packet"
            body=body.replace("PICK",f"{decl} extracted={prefix}saved.packet").replace("FIRSTCALL",f"{decl} fromCall={prefix}firstPacket(alias)")
            p.write_text(program.replace('BODY',body).replace('VALUE',str(expected if isinstance(expected,int) else 0)))
            r=run(compiler,'build',p,*args,'--emit-llvm',ir,'-o',exe,reject=None if isinstance(expected,int) else expected)
            if isinstance(expected,str):
                assert 'Backing lifetime ended here' in r.stderr;rlog=p.with_suffix('.log');rlog.write_text(r.stderr)
            else:
                run(exe)
                digest=hashlib.sha256(native_text(exe)).hexdigest();assert text.setdefault(case,digest)==digest
                audit_nested(run,sdk,ir,objs)
            results[case+'/'+style]=expected
        escaped=work/("escape-copied-record-"+style+".clyth")
        declared="view<Packet>" if style=="full" else "Packet"
        escaped.write_text("module-semantics: "+mode+"-by-default\nimport packets\n"
            "PacketRef leak(){Vector<Packet> rows=new Vector<Packet>();rows.push(new Packet([3,4]));"
            +declared+" child="+prefix+"rows[0];PacketRef wrapper=new PacketRef(child);return wrapper.deepCopy();}\n"
            "int32 main(){PacketRef escaped=leak();return escaped.packet.value;}")
        failure=run(compiler,"build",escaped,*args,"-o",escaped.with_suffix(""),reject="returned view outlives local backing")
        escaped.with_suffix(".log").write_text(failure.stderr);results["escape-copied-record/"+style]="CLY2103"
    return {'cases':results,'native_text':text}
