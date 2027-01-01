# SPDX-FileCopyrightText: 2026 Muhammad H. Ali
# SPDX-License-Identifier: MIT
"""Follow an incoming element and the scalar buffer it owns across a checked visit."""
import hashlib
import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory

from borrow_probes import native_text
from managed_exit_contracts import BODY, P, TYPES, audit_nested

VISITOR = f"void(may_clear {P}) preserves_on(End.Early)"
ACTIONS = f"""import packets
void visitPacket({P} ps){{
    if(ps[0].value==41){{ps[0].value=7;raise End.Early("before");}}
    ps.clear();
}}
void latePacket({P} ps){{ps.clear();raise End.Late("after");}}
"""
CASES = (
    ("child-live",41,"return hold(alias,visitPacket);",20),
    ("child-cleared",5,"return hold(alias,visitPacket);",0),
    ("caller-stale",5,"int32 n=hold(alias,visitPacket);return points[1];","CLY2101"),
    ("caller-restored",41,"try{int32 n=passPacket(alias,visitPacket);return 86;}catch(End.Early e){return points[1]+first.value;}",20),
    ("caught-clear",5,"int32 n=passPacket(alias,latePacket);return first.value;","CLY2101"),
    ("caller-late",41,"try{int32 n=hold(alias,latePacket);return 82;}catch(End.Late e){return points[1];}","CLY2101"),
    ("child-bounds",41,"try{int32 n=hold(alias,visitPacket);return 83;}catch(Exception.RuntimeException.NativeFailure e){return 67;}",67),
    ("new-after",5,"int32 n=hold(alias,visitPacket);alias.push(new Packet([3,5]));return alias[0].points[1];",5),
)


def qualify_managed_observers(run, compiler, sdk, work, styles):
    work.mkdir(exist_ok=True)
    bindings=[]
    objects=[]
    modules={}
    observations={}
    native={}
    with TemporaryDirectory(dir=work) as source_dir:
        directory=Path(source_dir)

        def module(name, source, archive):
            path=directory/(name+".clyth")
            path.write_text(source)
            run(compiler,"build-module",path,"--name",name,*bindings,"-o",archive)
            obj=archive.with_suffix(".o")
            obj.write_bytes(subprocess.check_output(["ar","p",archive,"unit.o"]))
            run("objcopy","--redefine-sym","free=nested_free",obj)
            return obj

        for name, source in (("packets",TYPES),("visit_packet",ACTIONS)):
            archive=work/(name+".cmod")
            objects.append(module(name,source,archive))
            bindings.extend(("--module",name+"="+str(archive)))
        for style,mode,_,prefix in styles:
            kind="view<Packet>" if style=="full" else "Packet"
            declare=f"{kind} first={prefix}rows[0];"
            params=f"{P} rows,{VISITOR} cb"
            header=f"module-semantics: {mode}-by-default\nimport packets\n"
            src=header+f"""
int32 hold({params}){{
    {declare}
    try{{cb(rows);return rows.size();}}catch(End.Early e){{return first.points[1]+first.value;}}
}}
int32 passPacket({params}){{
    {declare}
    try{{cb(rows);return rows.size();}}catch(End.Late e){{return rows.size();}}
}}
"""
            archive=work/(style+"-observer.cmod")
            obj=module("observation",src,archive)
            modules[style]=(archive,obj)
            for label, body in (
                ("stale-child","try{cb(rows);return 6;}catch(End.Late e){return first.points[1];}"),
                ("stale-on-return","cb(rows);return first.points[1];"),
                ("cleared-before","try{rows.clear();cb(rows);return 9;}catch(End.Early e){return first.points[1];}"),
            ):
                path=work/(label+"-"+style+".clyth")
                path.write_text(header+f"int32 readChild({params}){{{declare}{body}}}")
                failure=run(compiler,"build-module",path,"--name","invalid",*bindings,"-o",
                            work/"invalid.cmod",reject="CLY2101")
                assert "'first'" in failure.stderr and "Backing lifetime ended here" in failure.stderr
                path.with_suffix(".log").write_text(failure.stderr)
                observations[f"{label}/{style}"]="CLY2101"
    assert not directory.exists()
    for style,mode,_,prefix in styles:
        program=BODY.replace("MODE",mode).replace("import visit\nimport bridge","import visit_packet\nimport observation")
        for marker, kind, var, rhs in (("OWNER","Vector<Packet>","alias","packets"),
                                       ("FIRST","Packet","first","alias[0]"),
                                       ("POINTS","Vector<int32>","points","first.points")):
            declared=f"view<{kind}>" if style=="full" else kind
            program=program.replace("BIND_"+marker,f"{declared} {var}={prefix}{rhs};")
        for provider,(archive,obj) in modules.items():
            for label,initial,body,expected in CASES:
                path=work/f"{label}-{style}-{provider}.clyth"
                src=program.replace("BODY",f"first.value={initial};"+body)
                if label=="child-bounds":
                    src=src.replace("[11,13]","[11]")
                source=src.replace("VALUE",str(expected if isinstance(expected,int) else 0))
                path.write_text(source)
                ir=path.with_suffix(".ll")
                app=path.with_suffix("")
                failure=expected if isinstance(expected,str) else None
                result=run(compiler,"build",path,*bindings,"--module","observation="+str(archive),
                           "--emit-llvm",ir,"-o",app,reject=failure)
                if failure:
                    assert "Backing lifetime ended here" in result.stderr
                    path.with_suffix(".log").write_text(result.stderr)
                else:
                    run(app)
                    digest=hashlib.sha256(native_text(app)).hexdigest()
                    assert native.setdefault(label,digest)==digest
                    # Quarantine and count the original buffer, descriptor and record.
                    # Both a callee clear and a caller's lexical exit must drop all three.
                    audit_nested(run,sdk,ir,[*objects,obj])
                observations[f"{label}/{style}/{provider}"]=expected
    return {"cases":observations,"native_text":native,
            "audited_runs":sum(isinstance(value,int) for value in observations.values()),
            "loose_producer_sources_removed":True}
