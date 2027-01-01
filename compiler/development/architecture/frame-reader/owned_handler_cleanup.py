# SPDX-FileCopyrightText: 2026 Muhammad H. Ali
# SPDX-License-Identifier: MIT
"""Check release of an outer record that owns a vector and can borrow another object."""
from hashlib import sha256
from pathlib import Path
import re
import subprocess
from tempfile import TemporaryDirectory

from borrow_probes import native_text
from managed_exit_contracts import audit_nested

PACKET = """module-semantics: MODE-by-default
import packets
import visit_packet
import observation
int32 observe(view<Packet> packet,view<Vector<int32>> cells){return packet.value+cells[0];}
int32 decode(){
    Vector<Packet> signal=new Vector<Packet>();signal.push(new Packet([2,3]));signal[0].value=NUMBER;
    PLACEMENT
    RECORD alias=PREFIXheld; BUFFER cells=PREFIXalias.points;
    PacketRef captured=new PacketRef(alias);
    Packet other=new Packet([53,59]);BUFFER independent=PREFIXother.points;
    if(observe(alias,cells)!=11){return 95;}
    FLOW
}
int32 main(){MAIN}
"""
ENVELOPE = """module-semantics: MODE-by-default
import packets
import visit_packet
import observation
import envelope
int32 observe(view<Envelope> env,view<Vector<int32>> cells){return env.source.marker+cells[0];}
int32 decode(){
    Vector<Packet> signal=new Vector<Packet>();signal.push(new Packet([2,3]));signal[0].value=NUMBER;
    Stamp original=new Stamp();original.marker=17; PLACEMENT
    RECORD handle=PREFIXheld; BUFFER cells=PREFIXhandle.cells;
    STAMP external=PREFIXexternalOf(handle);
    if(observe(handle,cells)!=28){return 92;}
    FLOW
}
int32 main(){MAIN}
"""
HANDLER="try{int32 n=passPacket(signal,visitPacket);}catch(End.Early e){held=null;}"
TERMINAL="try{int32 n=passPacket(signal,visitPacket);}catch(End.Early e){held=null;return independent[1];}return cells[1];"
PACKET_CASES=[
    ("unrelated-early",41,HANDLER+"independent[0]=60;return other.points[0];",60),
    ("unrelated-normal",5,HANDLER+"independent[0]=60;return other.points[0];",60),
    ("old-record",41,HANDLER+"return alias.value;","CLY2101"),
    ("old-child",41,HANDLER+"return cells[1];","CLY2101"),
    ("stored-old",41,HANDLER+"return captured.packet.value;","CLY2101"),
    ("fresh-early",41,HANDLER+"held=new Packet([7,19]);return held.points[1];",19),
    ("fresh-normal",5,HANDLER+"held=new Packet([7,19]);return held.points[1];",19),
    ("failure-early",41,HANDLER+"signal.push(new Packet([7,19]));return independent[1];",59),
    ("failure-normal",5,HANDLER+"signal.push(new Packet([7,19]));return independent[1];",59),
    ("raise-early",41,HANDLER+'raise End.Late("joined");',"raise"),
    ("raise-normal",5,HANDLER+'raise End.Late("joined");',"raise"),
    ("terminal",41,TERMINAL,59),
    ("terminal-normal",5,TERMINAL,13),
]
ENVELOPE_CASES=[
    ("returned-external",41,HANDLER+"external.marker=23;return original.marker;",23),
    ("normal",5,HANDLER+"external.marker=29;return original.marker;",29),
    ("old-record",41,HANDLER+"return handle.source.marker;","CLY2101"),
    ("old-buffer",41,HANDLER+"return cells[1];","CLY2101"),
    ("external-destroyed",41,HANDLER+"original=null;return external.marker;","CLY2101"),
]

def qualify_owned_cleanup(run,compiler,sdk,work,styles):
    """A separate producer supplies the mixed-field record and its projected result."""
    bindings=[arg for key,name in (("packets","packets"),("visit_packet","visit_packet"),("observation","implicit-observer"))
              for arg in ("--module",key+"="+str(work/(name+".cmod")))]
    objects=[work/(n+".o") for n in ("packets","visit_packet","implicit-observer")]
    archive=work/"envelope.cmod"
    with TemporaryDirectory(dir=work) as directory:
        module=Path(directory)/"envelope.clyth"
        module.write_text("""import packets
struct Envelope {
    view<Stamp> source;
    Vector<int32> cells;
    constructor(view<Stamp> source,Vector<int32> cells){this.source=source;this.cells=cells.transfer();}
}
view<Stamp> externalOf(view<Envelope> envelope){return envelope.source;}
""")
        run(compiler,"build-module",module,"--name","envelope",*bindings[:2],"-o",archive)
    assert not module.exists()
    obj=archive.with_suffix(".o")
    obj.write_bytes(subprocess.check_output(["ar","p",archive,"unit.o"]))
    run("objcopy","--redefine-sym","free=nested_free",obj)
    values={}
    code={}
    uses={}
    audits=0
    failures=0
    for kind,template,cases,constructor in [
            ("Packet",PACKET,PACKET_CASES,"new Packet([11,13])"),
            ("Envelope",ENVELOPE,ENVELOPE_CASES,"new Envelope(original,[11,13])")]:
        imports=bindings if kind=="Packet" else [*bindings,"--module","envelope="+str(archive)]
        units=objects if kind=="Packet" else [*objects,obj]
        typename="packets.Packet" if kind=="Packet" else "envelope.Envelope"
        for placement in ("heap","local"):
            acquire=f"{kind} held={constructor};"
            if placement=="heap":
                acquire=f"Vector<{kind}> store=new Vector<{kind}>();store.push({constructor});{kind} held=store.transfer(0);"
            for style,mode,_,prefix in styles:
                source=template.replace("MODE",mode).replace("PLACEMENT",acquire).replace("PREFIX",prefix)
                for tag,typ in (("RECORD",kind),("BUFFER","Vector<int32>"),("STAMP","Stamp")):
                    source=source.replace(tag,f"view<{typ}>" if style=="full" else typ)
                for label,number,flow,want in cases:
                    inject=label.startswith("failure-")
                    main=f"return decode()-{want if isinstance(want,int) else 0};"
                    if inject:
                        main=f'try{{int32 n=decode();emitByte(78);return n-{want};}}catch(Exception.RuntimeException.NativeFailure e){{emitByte(70);return 0;}}'
                    if want=="raise":
                        main='try{int32 n=decode();return 92;}catch(End.Late e){if(e.message=="joined"){return 0;}return 91;}'
                    path=work/f"owned-{kind}-{placement}-{style}-{label}.clyth"
                    path.write_text(source.replace("NUMBER",str(number)).replace("FLOW",flow).replace("MAIN",main))
                    ir=path.with_suffix(".ll")
                    exe=path.with_suffix("")
                    rejected=(want=="CLY2101")
                    check=run(compiler,"build",path,*imports,"--emit-llvm",ir,"-o",exe,reject=want if rejected else None)
                    values["/".join((kind,placement,style,label))]=want
                    if rejected:
                        assert any(hint in check.stderr for hint in ("Backing lifetime ended here","This operation can end the backing lifetime"))
                        path.with_suffix(".log").write_text(check.stderr)
                        continue
                    actual=run(exe)
                    if inject: assert actual.stdout in (b"N","N")
                    key="/".join((kind,placement,label))
                    digest=sha256(native_text(exe)).hexdigest()
                    assert code.setdefault(key,digest)==digest
                    audit_nested(run,sdk,ir,units,owned_packet=True,packet_type=typename)
                    audits+=1
                    if inject:
                        audit_nested(run,sdk,ir,units,owned_packet=True,packet_type=typename,fail_packet=True)
                        failures+=1
                    if kind=="Packet" and style=="implicit" and label=="unrelated-early":
                        body=ir.read_text().split("@k.result.decode() {",1)[1].split("\n}",1)[0]
                        ptr=re.search(r"(%o\d+) = phi ptr \[[^\]]+\], \[null, %b\d+\]",body)[1]
                        optimized=work/f"owned-{placement}.optimized.ll"
                        run(sdk/"libexec/zig-c.sh","-Wno-override-module","-fno-discard-value-names",
                            "-S","-emit-llvm",ir,"-o",optimized)
                        operations=[line.strip() for line in optimized.read_text().splitlines()
                                    if re.search(re.escape(ptr)+r"(?![0-9])",line)]
                        assert any("icmp eq ptr" in line for line in operations)
                        assert any("@drop.packets.Packet" in line for line in operations)
                        assert all(any(op in line for op in ("phi ptr","icmp eq ptr","@drop.packets.Packet","@free(")) for line in operations)
                        assert any("@free(" in line for line in operations)==(placement=="heap")
                        uses[placement]=operations
    return {"cases":values,"text":code,"cleanup_pointer":uses,"audited_exits":audits,"allocation_failures":failures}
