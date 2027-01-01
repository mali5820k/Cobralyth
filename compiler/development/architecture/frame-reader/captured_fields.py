# SPDX-FileCopyrightText: 2026 Muhammad H. Ali
# SPDX-License-Identifier: MIT
"""Check the lifetime of borrowed fields held in copied wrappers across exceptional exits."""
from hashlib import sha256
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory

from borrow_probes import native_text
from managed_exit_contracts import audit_nested

WRAP = "PacketRef box=new PacketRef(first); PacketRef saved=box.deepCopy();"
READ = "saved.packet.points[1]+saved.packet.value"
CALL = "int32 n=passPacket(alias,visitPacket);"
LATE = "int32 n=hold(alias,latePacket);"
BOTH = 'if(stamps[0].marker==41){raise End.Early("first");} visitPacket(alias);raise End.Early("second");'
STALE = "record contains an expired view"
CASES = (
    ("keep", f"try{{{CALL}return 90;}}catch(End.Early e){{return {READ};}}", 20),
    ("mutate", f"try{{{CALL}return 90;}}catch(End.Early e){{saved.packet.value=29;return first.value+points[1];}}", 42),
    ("late", f"try{{{LATE}return 90;}}catch(End.Late e){{return {READ};}}", STALE),
    ("normal", f"{LATE}return {READ};", STALE),
    ("expired-entry", f"alias.clear();try{{raise End.Early(\"later\");}}catch(End.Early e){{return {READ};}}", STALE),
    ("same-leaf", f"try{{{BOTH}}}catch(End.Early e){{return {READ};}}", STALE),
    ("nested", f"try{{try{{{CALL}return 91;}}catch(End.Late e){{return 92;}}}}catch(End.Early e){{return {READ};}}", 20),
    ("nested-late", f"try{{try{{{LATE}return 91;}}catch(End.Early e){{return 92;}}}}catch(End.Late e){{return {READ};}}", STALE),
    ("translated", f'try{{try{{{CALL}return 91;}}catch(End.Early e){{raise End.Late("seen");}}}}catch(End.Late e){{return {READ};}}', 20),
    ("explicit-translation", f'try{{try{{raise End.Early("first");}}catch(End.Early e){{raise End.Late("second");}}}}catch(End.Late e){{return {READ};}}', 54),
    ("handler-clear", f"try{{{CALL}return 90;}}catch(End.Early e){{visitPacket(alias);return {READ};}}", STALE),
    ("same-leaf-direct", f'try{{if(stamps[0].marker==41){{raise End.Early("one");}}alias.clear();raise End.Early("two");}}catch(End.Early e){{return {READ};}}', STALE),
    ("clear-direct", f"try{{{CALL}return 80;}}catch(End.Early e){{alias.clear();return {READ};}}", STALE),
    ("clear-and-size", f"try{{{CALL}return 80;}}catch(End.Early e){{alias.clear();return packets.size();}}", 0),
    ("handler-continue", f"try{{{CALL}}}catch(End.Early e){{int32 observed=saved.packet.value;}}return {READ};", STALE),
    ("only-handler-continues", f"try{{{CALL}return 91;}}catch(End.Early e){{int32 observed=saved.packet.value;}}return {READ};", 20),
    ("separate-handlers", f"try{{{CALL}return 90;}}catch(End.Late e){{return 91;}}catch(End.Early e){{return {READ};}}", 20),
    ("multiple-incoming", f"try{{{CALL}return 90;}}catch(Exception e){{return {READ};}}", STALE),
    ("rewrap", f'alias.clear();alias.push(new Packet([3,5]));PacketRef fresh=new PacketRef(alias[0]);try{{raise End.Early("ok");}}catch(End.Early e){{return fresh.packet.points[1];}}', 5),
)

def qualify_captured_fields(run, compiler, sdk, work, styles, providers):
    results={}
    code={}
    for style, _, _, _ in styles:
        for provider in providers:
            bindings=[arg for module, filename in (("packets","packets"),("visit_packet","visit_packet"),
                                                    ("observation", provider+"-observer"))
                      for arg in ("--module",module+"="+str(work/(filename+".cmod")))]
            template=(work/f"caller-restored-{style}-{provider}.clyth").read_text()
            start=template.index("first.value=41;")
            end=template.index("\n}",start)
            for name, body, expected in CASES:
                path=work/f"wrapper-{name}-{style}-{provider}.clyth"
                source=template[:start]+WRAP+"first.value=41;"+body+template[end:]
                source=source.replace("decode()-20","decode()-"+str(expected if isinstance(expected,int) else 0))
                path.write_text(source)
                ir=path.with_suffix(".ll")
                exe=path.with_suffix("")
                check=run(compiler,"build",path,*bindings,"--emit-llvm",ir,"-o",exe,
                          reject=expected if isinstance(expected,str) else None)
                if isinstance(expected,str):
                    assert "CLY2101" in check.stderr and "'packet'" in check.stderr, check.stderr
                    assert "This operation can end the backing lifetime." in check.stderr, check.stderr
                    path.with_suffix(".log").write_text(check.stderr)
                else:
                    run(exe)
                    native=sha256(native_text(exe)).hexdigest()
                    assert code.setdefault(name,native)==native
                    audit_nested(run,sdk,ir,[work/"packets.o",work/"visit_packet.o",work/(provider+"-observer.o")])
                results[f"{name}/{style}/{provider}"]=expected
    return {"cases":results,"native_text":code,"audited_runs":sum(isinstance(x,int) for x in results.values())}


def qualify_field_origins(run, compiler, sdk, work, styles):
    """Visit two directories in order. Early in the second visit may follow a clear of the first."""
    imports=["--module","packets="+str(work/"packets.cmod"),"--module","visit_packet="+str(work/"visit_packet.cmod")]
    archive=work/"two_visits.cmod"
    with TemporaryDirectory(dir=work) as directory:
        path=Path(directory)/"two_visits.clyth"
        path.write_text("""import packets
void twice(view<Vector<Packet>> a,view<Vector<Packet>> b,
           void(may_clear view<Vector<Packet>>) preserves_on(End.Early) visit) {
    visit(a);
    visit(b);
}
""")
        run(compiler,"build-module",path,"--name","two_visits",*imports,"-o",archive)
        obj=archive.with_suffix(".o")
        obj.write_bytes(subprocess.check_output(["ar","p",archive,"unit.o"]))
        run("objcopy","--redefine-sym","free=nested_free",obj)
    assert not path.exists()
    imports.extend(("--module","two_visits="+str(archive)))
    cases={}
    machine={}
    for style,mode,_,prefix in styles:
        kind="view<Packet>" if style=="full" else "Packet"
        vec="view<Vector<Packet>>" if style=="full" else "Vector<Packet>"
        base=f"""module-semantics: {mode}-by-default
import packets
import visit_packet
import two_visits
int32 observe(view<Packet> p, view<Vector<int32>> cells) {{return cells[0]+p.value;}}
int32 decode() {{
    Vector<Packet> a=new Vector<Packet>();a.push(new Packet([2,3]));
    Vector<Packet> b=new Vector<Packet>();b.push(new Packet([7,11]));b[0].value=41;
    {kind} first={prefix}firstPacket(a);{kind} second={prefix}firstPacket(b);
    {vec} left={prefix}a; {vec} right={prefix}b;
    if(observe(second,second.points)!=48){{return 98;}}
    PacketRef original=new PacketRef(ORIGIN); PacketRef saved=original.deepCopy();
    BODY
}}
int32 main(){{return decode()-EXPECTED;}}
"""
        read="saved.packet.value+saved.packet.points[1]"
        # Both calls may clear on success. Only the first position may have
        # been cleared when Early reaches this catch, whichever actual it names.
        for label,origin,call,readback,expected in (
                ("second","second","left,right","return "+read+";",18),
                ("first","first","left,right","return "+read+";",STALE),
                ("second-direct","second","left,right","return second.value+second.points[1];",18),
                ("first-direct","first","left,right","return first.value;","CLY2101"),
                ("same-actual","second","right,right","return "+read+";",STALE),
                ("untouched","second","left,left","return "+read+";",52),
                ("write-back","second","left,right","saved.packet.value=19;return second.value;",19),
                ("broad-catch","second","left,right","return "+read+";",STALE),
                ("early-first","second","right,left","return "+read+";",STALE),
                ("rebound-origin","first","left,right","return "+read+";",18),
                ("expired-at-entry","first","left,right","return "+read+";",STALE)):
            prefix_body=""
            if label=="rebound-origin":
                prefix_body="saved.packet=second;"
            if label=="expired-at-entry":
                prefix_body="left.clear();left.push(new Packet([2,3]));"
            if label=="untouched":
                # Raise in the first actual. The watched second actual is unused.
                prefix_body="a[0].value=41;"
            exception="Exception" if label=="broad-catch" else "End.Early"
            body=prefix_body+f"try{{twice({call},visitPacket);return 99;}}catch({exception} e){{{readback}}}"
            path=work/f"two-visits-{label}-{style}.clyth"
            path.write_text(base.replace("ORIGIN",origin).replace("BODY",body).replace("EXPECTED",str(expected if isinstance(expected,int) else 0)))
            app=path.with_suffix(""); ir=path.with_suffix(".ll")
            result=run(compiler,"build",path,*imports,"--emit-llvm",ir,"-o",app,
                       reject=expected if isinstance(expected,str) else None)
            if isinstance(expected,str):
                path.with_suffix(".log").write_text(result.stderr)
            else:
                run(app)
                digest=sha256(native_text(app)).hexdigest()
                assert machine.setdefault(label,digest)==digest
                audit_nested(run,sdk,ir,[work/"packets.o",work/"visit_packet.o",obj])
            cases[f"{label}/{style}"]=expected
    return {"cases":cases,"native_text":machine,"audited_runs":sum(isinstance(x,int) for x in cases.values())}


def qualify_guarded_fields(run, compiler, sdk, work, styles):
    imports=[arg for name in ("packets","visit_packet")
             for arg in ("--module", name+"="+str(work/(name+".cmod")))]
    results={}
    native={}
    for style, mode, _, prefix in styles:
        record="view<Packet>" if style=="full" else "Packet"
        vector="view<Vector<Packet>>" if style=="full" else "Vector<Packet>"
        base=f"""module-semantics: {mode}-by-default
import packets
import visit_packet
int32 observe(view<Packet> p,view<Vector<int32>> cells){{return p.value+cells[0];}}
int32 readOther(bool side){{
    Vector<Packet> a=new Vector<Packet>();a.push(new Packet([2,3]));
    Vector<Packet> b=new Vector<Packet>();b.push(new Packet([7,11]));
    {record} first={prefix}firstPacket(a);{record} second={prefix}firstPacket(b);
    if(observe(second,second.points)!=7){{return 99;}}
    PacketRef left=new PacketRef(first); PacketRef original=new PacketRef(second);
    PacketRef right=original.deepCopy();
    {vector} selected={prefix}b;
    if(side){{selected=a;}}else{{selected=b;}}
    FLOW
}}
int32 main(){{if(readOther(true)!=11){{return 1;}}return readOther(false)-3;}}
"""
        guarded="if(side){return right.packet.points[1];}return left.packet.points[1];"
        wrong="if(side){return left.packet.points[1];}return right.packet.points[1];"
        call="visitPacket(selected);"
        catch="try{latePacket(selected);return 90;}catch(End.Late e){"
        for name, code, expected in (
                ("opposite",call+guarded,None),
                ("drop-other-name","first=null;second=null;"+call+guarded,None),
                ("selected",call+wrong,STALE),
                ("changed",call+"side=!side;"+guarded,STALE),
                ("unguarded",call+"return right.packet.value;",STALE),
                ("late-opposite",catch+guarded+"}",None),
                ("late-selected",catch+wrong+"}",STALE),
                ("parent-opposite",catch.replace("End.Late","Exception")+guarded+"}",None),
                ("parent-selected",catch.replace("End.Late","Exception")+wrong+"}",STALE),
                ("second-clear",call+"b.clear();"+guarded,STALE)):
            path=work/f"guarded-wrapper-{name}-{style}.clyth"
            path.write_text(base.replace("FLOW",code)); ir=path.with_suffix(".ll"); exe=path.with_suffix("")
            result=run(compiler,"build",path,*imports,"--emit-llvm",ir,"-o",exe,reject=expected)
            if expected:
                path.with_suffix(".log").write_text(result.stderr)
            else:
                run(exe)
                digest=sha256(native_text(exe)).hexdigest()
                assert native.setdefault(name,digest)==digest
                audit_nested(run,sdk,ir,[work/"packets.o",work/"visit_packet.o"],entry="readOther",calls=2)
            results[name+"/"+style]=expected or [11,3]
    return {"cases":results,"native_text":native,"audited_exits":2*sum(isinstance(x,list) for x in results.values())}


def qualify_field_code(run, compiler, sdk, work, styles):
    from callback_codegen import module_instructions

    destination=work/"field-code"
    destination.mkdir(exist_ok=True)
    sections=None
    for style,mode,_,prefix in styles:
        record="view<Packet>" if style=="full" else "Packet"
        box="view<PacketRef>" if style=="full" else "PacketRef"
        path=destination/(style+".clyth")
        path.write_text(f"""module-semantics: {mode}-by-default
import packets
int32 field(view<Packet> input){{{record} item={prefix}input;return item.value;}}
int32 held(view<PacketRef> input){{{box} item={prefix}input;return item.packet.value;}}
""")
        archive=path.with_suffix(".cmod");obj=path.with_suffix(".o")
        run(compiler,"build-module",path,"--module","packets="+str(work/"packets.cmod"),"--name","access","-o",archive)
        obj.write_bytes(subprocess.check_output(["ar","p",archive,"unit.o"]))
        observed=module_instructions(obj)
        if sections is None:
            sections=observed
        else:
            assert sections==observed,style
        path.with_suffix(".asm").write_bytes(subprocess.check_output(["objdump","-dr",obj]))
    reference=destination/"reference.c"
    reference.write_text("""struct Packet { int value; void *points; };
struct Ref { struct Packet *packet; };
int field(const struct Packet *p) { return p->value; }
int held(const struct Ref *b) { return b->packet->value; }
""")
    control=reference.with_suffix(".o")
    run(sdk/"libexec/zig-c.sh","-O2","-fomit-frame-pointer","-ffunction-sections","-c",reference,"-o",control)
    reference.with_suffix(".asm").write_bytes(subprocess.check_output(["objdump","-dr",control]))
    matched={}
    for name in ("field","held"):
        native=native_text(obj,".text.f.access."+name)
        assert native==native_text(control,".text."+name),name
        matched[name]=native.hex()
    return {"c_reference_bytes":matched,"sections":sections}
