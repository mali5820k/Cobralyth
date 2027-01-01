# SPDX-FileCopyrightText: 2026 Muhammad H. Ali
# SPDX-License-Identifier: MIT
"""Extract a packet from a copied wrapper in another module, then release either backing."""
from hashlib import sha256
from pathlib import Path
import re
import subprocess
from tempfile import TemporaryDirectory

from borrow_probes import native_text
from managed_exit_contracts import audit_nested

def cleanup_code(run, sdk, work):
    evidence={}
    for placement,case in (("stack","mixed-continue"),("heap","heap-drop")):
        ir=work/f"extract-{case}-implicit-copy.ll"
        body=ir.read_text().split("@k.result.decode() {",1)[1].split("\n}",1)[0]
        pointers=re.findall(r"(%o\d+) = phi ptr \[([^\]]+)\], \[null, %b\d+\]",body)
        assert len(pointers)==1, pointers
        pointer=pointers[0][0]
        out=work/f"{placement}-release.optimized.ll"
        run(sdk/"libexec/zig-c.sh","-Wno-override-module","-fno-discard-value-names",
            "-S","-emit-llvm",ir,"-o",out)
        uses=[line.strip() for line in out.read_text().splitlines()
              if re.search(re.escape(pointer)+r"(?![0-9])",line)]
        if placement=="stack":
            assert not uses, uses
        else:
            assert sum(" = phi ptr " in line for line in uses)==1,uses
            assert any("@free(" in line for line in uses),uses
            assert all(" = phi ptr " in line or "@free(" in line for line in uses),uses
        evidence[placement]={"before_optimization":pointer,"optimized_uses":uses}
    return evidence

def qualify_extracted_fields(run, compiler, sdk, work, styles):
    imports=[arg for name in ("packets","visit_packet")
             for arg in ("--module",name+"="+str(work/(name+".cmod")))]
    providers={}
    with TemporaryDirectory(dir=work) as directory:
        for mode in ("copy","share"):
            source=Path(directory)/"access.clyth"
            source.write_text(f"""module-semantics: {mode}-by-default
import packets
view<Packet> unpack(view<PacketRef> wrapper){{return wrapper.packet;}}
int32 field(view<PacketRef> wrapper){{return wrapper.packet.value;}}
""")
            archive=work/("access-"+mode+".cmod")
            run(compiler,"build-module",source,"--name","access",*imports,"-o",archive)
            obj=archive.with_suffix(".o")
            obj.write_bytes(subprocess.check_output(["ar","p",archive,"unit.o"]))
            run("objcopy","--redefine-sym","free=nested_free",obj)
            providers[mode]=(archive,obj)
    assert not source.exists()
    values={}
    fault_runs=0
    machine={}
    for style,mode,_,prefix in styles:
        packet="view<Packet>" if style=="full" else "Packet"
        wrapper="view<PacketRef>" if style=="full" else "PacketRef"
        stock=(work/f"caller-restored-{style}-implicit.clyth").read_text()
        stock=stock.replace("import packets","import packets\nimport access")
        stock=stock.replace("int32 decode()", "int32 identify(view<PacketRef> h){return h.packet.value;}\nint32 decode()")
        start=stock.index("first.value=41;")
        stock=stock[:start]+"""PacketRef box=new PacketRef(first);
    PacketRef saved=box.deepCopy(); if(identify(saved)!=0){return 94;}
    BIND sibling=BORROWsaved; first.value=41;
    FLOW
}
int32 main(){MAIN}
"""
        stock=stock.replace("BIND sibling=BORROWsaved",f"{wrapper} sibling={prefix}saved")
        early="try{int32 n=passPacket(alias,visitPacket);return 99;}catch(End.Early e){"
        late="try{int32 n=hold(alias,latePacket);return 99;}catch(End.Late e){"
        extract=f"{packet} recovered={prefix}unpack(saved);"
        for provider,(archive,obj) in providers.items():
            args=[*imports,"--module","access="+str(archive),"--module","observation="+str(work/"implicit-observer.cmod")]
            mixed='try{int32 n=passPacket(alias,visitPacket);}catch(End.Early e){saved=null;}'
            append='packets.push(new Packet([3,5]));'
            split=('try{if(first.value==41){raise End.Early("left");}raise End.Late("right");}'
                   'catch(End.Early e){saved=null;}catch(End.Late e){also=null;}')
            for name,flow,want in (
                    ("write",early+extract+"recovered.value=17;return field(saved)+packets[0].value;}",34),
                    ("drop-wrapper",early+extract+"saved=null;return recovered.value;}",7),
                    ("drop-before-return",early+extract+"saved=null;return first.value+recovered.points[1];}",20),
                    ("drop-then-raise",early+extract+'saved=null;recovered.value=17;raise End.Late("after release");}',"raised"),
                    ("normal-release",extract+"saved=null;return recovered.value;",41),
                    ("wrapper-sibling",early+extract+"saved=null;return sibling.packet.value;}","CLY2101"),
                    ("drop-backing",early+extract+"alias.clear();return recovered.value;}","CLY2101"),
                    ("stale-argument",late+extract+"return recovered.value;}","CLY2101"),
                    ("unmatched", 'try{if(first.value==0){raise End.Early("early");}raise End.Late("unmatched");}catch(End.Early e){saved=null;return 99;}',"raised-unmatched"),
                    ("fallthrough",early+extract+"saved=null;}return sibling.packet.value;","CLY2101"),
                    ("fallthrough-backing",early+extract+"saved=null;}return packets[0].value;",7),
                    ("fallthrough-unmatched",'try{if(first.value==0){raise End.Early("early");}raise End.Late("unmatched");}catch(End.Early e){saved=null;}return packets[0].value;',"raised-unmatched"),
                    ("mixed-cleanup","try{int32 n=passPacket(alias,visitPacket);}catch(End.Early e){saved=null;}return packets.size();",1),
                    ("mixed-normal","first.value=5;try{int32 n=passPacket(alias,visitPacket);}catch(End.Early e){saved=null;}return packets.size();",0),
                    ("mixed-continue","try{int32 n=passPacket(alias,visitPacket);}catch(End.Early e){saved=null;}packets.push(new Packet([3,5]));return packets.size();",2),
                    ("mixed-normal-work","first.value=5;try{int32 n=passPacket(alias,visitPacket);}catch(End.Early e){saved=null;}packets.push(new Packet([3,5]));return packets.size();",1),
                    ("mixed-stale-sibling","try{int32 n=passPacket(alias,visitPacket);}catch(End.Early e){saved=null;}int32 count=packets.size();return sibling.packet.value;","CLY2101"),
                    ("mixed-reassign",mixed+"saved=new PacketRef(packets[0]);return saved.packet.value;",7),
                    ("mixed-two",mixed.replace("saved=null;","saved=null;also=null;")+append+"return packets.size();",2),
                    ("two-handlers-left",split+append+"return packets.size();",2),
                    ("two-handlers-right","first.value=5;"+split+append+"return packets.size();",2),
                    ("two-handlers-stale",split+"return sibling.packet.value;","CLY2101"),
                    ("heap-drop",mixed+append+"return packets.size();",2),
                    ("heap-keep","first.value=5;"+mixed+append+"return packets.size();",1),
                    ("heap-extracted-stale",extract+"alias.clear();return recovered.value;","CLY2101"),
                    ("heap-field-stale","alias.clear();return saved.packet.value;","CLY2101"),
                    ("mixed-raise",'try{int32 n=passPacket(alias,visitPacket);}catch(End.Early e){saved=null;}raise End.Late("after release");',"raised"),
                    ("mixed-normal-raise",'first.value=5;try{int32 n=passPacket(alias,visitPacket);}catch(End.Early e){saved=null;}raise End.Late("after release");',"raised")):
                path=work/f"extract-{name}-{style}-{provider}.clyth"
                if want in ("raised","raised-unmatched"):
                    message="after release" if want=="raised" else "unmatched"
                    main='try{int32 result=decode();return 91;}catch(End.Late e){if(e.message=="'+message+'"){return 0;}return 92;}'
                else:
                    main=f"return decode()-{want if isinstance(want,int) else 0};"
                source=stock
                if name.startswith("heap-"):
                    source=source.replace("PacketRef saved=box.deepCopy();",
                        "Vector<PacketRef> holders=new Vector<PacketRef>();holders.push(new PacketRef(first));"
                        "PacketRef saved=holders.transfer(0);")
                if name=="mixed-two" or name.startswith("two-handlers-"):
                    source=source.replace("int32 decode()", "int32 identifySecond(view<PacketRef> h){return h.packet.value;}\nint32 decode()")
                    source=source.replace("first.value=41;",
                        "PacketRef also=box.deepCopy();if(identifySecond(also)!=0){return 93;}first.value=41;")
                inject=name in ("mixed-continue","mixed-normal-work","heap-drop","heap-keep")
                if inject:
                    main=f'try{{int32 result=decode();emitByte(78);return result-{want};}}catch(Exception.RuntimeException.NativeFailure e){{emitByte(70);return 0;}}'
                path.write_text(source.replace("FLOW",flow).replace("MAIN",main));exe=path.with_suffix("");ir=path.with_suffix(".ll")
                failure=want if isinstance(want,str) and not want.startswith("raised") else None
                check=run(compiler,"build",path,*args,"--emit-llvm",ir,"-o",exe,reject=failure)
                if failure:
                    path.with_suffix(".log").write_text(check.stderr)
                    if name=="mixed-stale-sibling":
                        line=next(i for i,t in enumerate(path.read_text().splitlines(),1) if "int32 count=" in t)
                        column=path.read_text().splitlines()[line-1].index("saved=null")+1
                        assert f":{line}:{column}" in check.stderr.split("Backing lifetime ended here.",1)[1]
                else:
                    result=run(exe)
                    if inject: assert result.stdout in (b"N","N"),result.stdout
                    digest=sha256(native_text(exe)).hexdigest()
                    assert machine.setdefault(name,digest)==digest
                    objects=[work/"packets.o",work/"visit_packet.o",work/"implicit-observer.o",obj]
                    audit_nested(run,sdk,ir,objects,wrapper=True)
                    if inject:
                        audit_nested(run,sdk,ir,objects,wrapper=True,fail_packet=True)
                        fault_runs+=1
                values[f"{name}/{style}/{provider}"]=want
    return {"cases":values,"cleanup_codegen":cleanup_code(run,sdk,work),"native_text":machine,"injected_failures":fault_runs,"audited_runs":sum(isinstance(v,int) or v.startswith("raised") for v in values.values())}
