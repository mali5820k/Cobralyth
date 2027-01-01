# SPDX-FileCopyrightText: 2026 Muhammad H. Ali
# SPDX-License-Identifier: MIT
"""Compile a scalar observer separately and keep the caller's loan across its outgoing exceptions."""
from pathlib import Path
from tempfile import TemporaryDirectory
import hashlib
import subprocess

from borrow_probes import native_text
from callback_contracts import PROGRAM
from callback_codegen import module_instructions
from exception_probes import build_audit
from exit_contracts import ACTIONS, EARLY, EVENTS, FORWARD, LAST, V

ENTRY = """int32 check(){
    Vector<Reading> rows=new Vector<Reading>();rows.push(new Reading());rows[0].value=INITIAL;
    BIND
    BODY
}
int32 main(){int32 actual=check();if(actual!=EXPECTED){emitNumber(actual);return 1;}return 0;}
"""

CASES = {
    "direct-preserve": (41, "return directRead(rows,before);", 48),
    "direct-clear": (5, "return directRead(rows,before);", 0),
    "direct-normal-stale": (5, "int32 n=directRead(rows,before);return outside.value;", "CLY2101"),
    "guarded-true": (41, "return guardedRead(rows,before);", 48),
    "guarded-false": (5, "return guardedRead(rows,before);", 5),
    "nested-early": (41, "return nestedRead(rows,before);", 48),
    "nested-late": (41, "return nestedRead(rows,after);", 71),
    "caught-clear-return": (41, "int32 n=nestedRead(rows,after);return outside.value;", "CLY2101"),
    "preserving-handler": (41, "return observe(rows,before);", 48),
    "normal-clear": (5, "int32 n=observe(rows,before);return n+rows.size();", 0),
    "return-expression-stale": (5, "return observe(rows,before)+outside.value;", "CLY2101"),
    "initializer-stale": (5, "int32 n=observe(rows,before)+outside.value;return n;", "CLY2101"),
    "outer-stale": (5, "int32 n=observe(rows,before);return outside.value;", "CLY2101"),
    "outgoing-early": (41, 'try {int32 n=through(rows,before);return 99;}catch(VisitError.Early e){if(e.identity!="readings::VisitError.Early" || e.message!="early"){return 95;}return outside.value+outside.seen;}', 48),
    "outgoing-late": (5, "try {int32 n=through(rows,after);return 99;}catch(VisitError.Late e){return outside.value;}", "CLY2101"),
    "outer-parent": (5, "try {int32 n=through(rows,after);return 99;}catch(VisitError e){return outside.value;}", "CLY2101"),
    "translated": (41, "return translateValue(rows,before);", 48),
}


def qualify_borrowed_visitors(run, compiler, work, styles):
    work.mkdir(exist_ok=True)
    dependencies = []
    results, code, modules = {}, {}, {}

    def binding(style, prefix, dest):
        kind = "view<Reading>" if style == "full" else "Reading"
        return f"{kind} {dest}={prefix}rows[0];"

    with TemporaryDirectory(dir=work) as source_directory:
        producer = Path(source_directory)
        def build(name, text, out, bindings):
            path = producer/(name+".clyth")
            path.write_text(text)
            run(compiler, "build-module", path, "--name", name, *bindings, "-o", out)

        for name, source in (("readings", EVENTS), ("actions", ACTIONS), ("forwarding", FORWARD), ("final", LAST)):
            unit = work/(name+".cmod")
            build(name, source, unit, dependencies)
            dependencies.extend(("--module", name+"="+str(unit)))
        for style, mode, _, prefix in styles:
            header = f"module-semantics: {mode}-by-default\nimport readings\nimport actions\nimport forwarding\n"
            old = binding(style, prefix, "old")
            params = f"{V} rows,{EARLY} cb"
            source = header + f"""
int32 observe({params}) {{
    {old} try {{cb(rows,rows);return rows.size();}}
    catch(VisitError.Early e){{return old.value+old.seen;}}
}}
int32 through({params}) {{
    {old} try {{cb(rows,rows);return 6;}}
    catch(VisitError.Wrapped e){{return 33;}}
}}
int32 translateValue({params}) {{
    {old} try {{translate(rows,rows,cb);return 91;}}
    catch(VisitError.Wrapped e){{return old.value+old.seen;}}
}}
"""
            source += f"""
int32 directRead({params}) {{
    {old} try {{
        if(rows[0].value==5){{rows.clear();raise VisitError.Late("cleared");}}
        else{{cb(rows,rows);return rows.size();}}
    }}catch(VisitError.Early e){{return old.value+old.seen;}}
    catch(VisitError.Late e){{return rows.size();}}
}}
int32 guardedRead({params}) {{
    {old} try {{
        if(rows[0].value==41){{cb(rows,rows);return rows.size();}}
        else{{return old.value;}}
    }}catch(VisitError.Early e){{return old.value+old.seen;}}
}}
int32 nestedRead({params}) {{
    {old} try {{try {{cb(rows,rows);return rows.size();}}catch(VisitError.Late e){{return 71;}}}}
    catch(VisitError.Early e){{return old.value+old.seen;}}
}}
int32 observeNext({params}) {{
    {old.replace("rows[0]", "rows[1]")} try {{cb(rows,rows);return rows.size();}}
    catch(VisitError.Early e){{return old.value+old.seen;}}
}}
"""
            out = work/(style+"-observer.cmod")
            build("observer", source, out, dependencies)
            modules[style] = out
            for name, body in (
                ("direct-clear", 'try{rows.clear();raise VisitError.Early("after");}catch(VisitError.Early e){return old.value;}'),
                ("already-ended", 'try{rows.clear();cb(rows,rows);return rows.size();}catch(VisitError.Early e){return old.value;}'),
                ("same-exit", 'try{if(rows.size()>1){raise VisitError.Early("before");}rows.clear();raise VisitError.Early("after");}catch(VisitError.Early e){return old.value;}'),
                ("guard-join", "try{if(rows.size()>0){cb(rows,rows);}return old.value;}catch(VisitError.Early e){return 99;}"),
                ("nested-late", "try{try{cb(rows,rows);return 13;}catch(VisitError.Late e){return old.value;}}catch(VisitError.Early e){return 19;}"),
                ("nested-parent", "try{try{cb(rows,rows);return 13;}catch(VisitError.Wrapped e){return 7;}}catch(VisitError e){return old.value;}"),
                ("normal", "try{cb(rows,rows);return old.value;}catch(Exception e){return 99;}"),
                ("late", "try{cb(rows,rows);return 99;}catch(VisitError.Late e){return old.value;}"),
            ):
                path = producer/("bad-"+style+"-"+name+".clyth")
                path.write_text(header + f"int32 invalidObserver({params}){{{old} {body}}}")
                output = run(compiler,"build-module",path,"--name","bad",*dependencies,"-o",work/"bad.cmod",reject="CLY2101")
                assert "'old'" in output.stderr and "Backing lifetime ended here" in output.stderr
                (work/(path.stem+".log")).write_text(output.stderr)
                results[f"invalid-producer/{style}/{name}"] = "CLY2101"
    # Only archives survive. No application below can obtain a loose producer source.
    assert not producer.exists()
    members = subprocess.check_output(["ar", "t", modules["full"]], text=True).splitlines()
    assert set(members) == {"unit.o", "interface.clyth", "module.bind"}
    for style, mode, _, prefix in styles:
        for producer_style, module in modules.items():
            for label, (initial, body, expected) in CASES.items():
                source = f"module-semantics: {mode}-by-default\nimport readings\nimport actions\nimport observer\n"
                source += ENTRY.replace("INITIAL",str(initial)).replace("BIND",binding(style,prefix,"outside")).replace(
                    "BODY",body).replace("EXPECTED",str(expected if isinstance(expected,int) else 0))
                app = work/f"{label}-{style}-{producer_style}"
                path = app.with_suffix(".clyth")
                path.write_text(source)
                failed = isinstance(expected,str)
                output = run(compiler,"build",path,*dependencies,"--module","observer="+str(module),
                             "-o",app,reject=expected if failed else None)
                if failed:
                    assert "'outside'" in output.stderr and "Backing lifetime ended here" in output.stderr
                    path.with_suffix(".log").write_text(output.stderr)
                else:
                    run(app)
                    digest = hashlib.sha256(native_text(app)).hexdigest()
                    assert code.setdefault(label,digest)==digest,(label,style,producer_style)
                results[f"{label}/{style}/{producer_style}"] = expected
            # An unknown incoming length is still checked at runtime. If the
            # callback ran first, its distinct exception would reach main.
            for label, setup, invocation, expected in (
                ("empty", "", "observe", 0),
                ("offset-out-of-range", "rows.push(new Reading());", "observeNext", 0),
                ("offset-live", "rows.push(new Reading());rows.push(new Reading());rows[1].value=72;", "observeNext", 72),
            ):
                app=work/f"{label}-{style}-{producer_style}"
                # An empty or short vector must take the bounds-exception edge.
                # A mistaken normal return of zero must also fail this test.
                on_return = "return got;" if label == "offset-live" else "return 95;"
                source=f"""module-semantics: {mode}-by-default
import readings
import observer
void stopNow({V} left,{V} right){{raise VisitError.{("Early" if expected else "Wrapped")}("signal");}}
int32 check(){{Vector<Reading> rows=new Vector<Reading>();{setup}
    try{{int32 got={invocation}(rows,stopNow);{on_return}}}
    catch(Exception.RuntimeException.NativeFailure e){{
        if(e.message=="directory index out of range"){{return 0;}}return 96;
    }}
}}
int32 main(){{int32 actual=check();if(actual!={expected}){{emitNumber(actual);return 1;}}return 0;}}
"""
                path=app.with_suffix(".clyth");path.write_text(source)
                run(compiler,"build",path,*dependencies,"--module","observer="+str(module),"-o",app)
                run(app)
                digest=hashlib.sha256(native_text(app)).hexdigest()
                assert code.setdefault(label,digest)==digest
                results[f"{label}/{style}/{producer_style}"]=expected
    # Select the object and the container independently, or with the same
    # unchanged predicate. This catches a proof that keeps only the set of
    # possible owners and forgets which path selected each one.
    for style, mode, row, prefix in styles:
        vector = "view<Vector<Reading>>" if style == "full" else "Vector<Reading>"
        base = PROGRAM.replace("MODE",mode).replace("int32 decode()", "int32 decode(bool flip,bool choose)")
        base = base.replace("BIND_A",f"{row} a={prefix}primary[0];").replace("BIND_B",f"{row} b={prefix}other[0];")
        for label, predicate, left, right, read, valid in (
            ("same","flip","a","b","return held.value;",False),
            ("complement","flip","b","a","return held.value;",True),
            ("independent","choose","b","a","return held.value;",False),
            ("independent-guard","choose","a","b","if(flip){return held.value;}return 0;",False),
        ):
            setup = f"""{row} held={prefix}a; if({predicate}){{held={left};}}else{{held={right};}}
                {vector} dest={prefix}primary; if(flip){{dest=primary;}}else{{dest=other;}}
                Vector<Reading> trigger=new Vector<Reading>(); trigger.push(new Reading());"""
            for exit_kind, action in (
                ("normal", "relay(trigger,dest,before);"+read),
                ("late", "try{relay(trigger,dest,after);return 84;}catch(VisitError.Late e){"+read+"}"),
            ):
                name = f"choices-{label}-{exit_kind}"
                app=work/(name+"-"+style)
                path=app.with_suffix(".clyth")
                path.write_text(base.replace("BODY",setup+action).replace("return decode()-EXPECTED;",
                    "if(decode(true,true)!=5 || decode(true,false)!=5){return 1;}"
                    "if(decode(false,true)!=41){return 2;}return decode(false,false)-41;"))
                output=run(compiler,"build",path,*dependencies,"-o",app,reject=None if valid else "CLY2101")
                if valid:
                    run(app)
                    digest=hashlib.sha256(native_text(app)).hexdigest()
                    assert code.setdefault(name,digest)==digest
                else:
                    assert "'held'" in output.stderr and "Backing lifetime ended here" in output.stderr
                    path.with_suffix(".log").write_text(output.stderr)
                results[name+"/"+style]=[5,41] if valid else "CLY2101"
    reference = None
    for style, unit in modules.items():
        obj=work/(style+"-observer.o")
        obj.write_bytes(subprocess.check_output(["ar","p",unit,"unit.o"]))
        instructions=module_instructions(obj)
        if reference is None:
            reference=instructions
        else:
            assert reference==instructions, (style, [k for k in instructions if instructions[k]!=reference.get(k)])
    (work/"observer.asm").write_text("".join(row["disassembly"] for row in reference.values()))
    section_hashes={name:entry["sha256"] for name,entry in reference.items()}
    releases = {}
    for style, mode, row, prefix in styles:
        app=work/("both-owners-"+style)
        path=app.with_suffix(".clyth")
        source=PROGRAM.replace("MODE",mode).replace("import actions","import actions\nimport observer")
        source=source.replace("BIND_A",f"{row} a={prefix}primary[0];").replace("BIND_B",f"{row} b={prefix}other[0];")
        path.write_text(source.replace("BODY",
            "int32 x=directRead(primary,before);int32 y=directRead(other,before);"
            "return x+y+cast<int32>(primary.size())+cast<int32>(other.size());").replace("EXPECTED","49"))
        ir=app.with_suffix(".ll")
        bindings=[*dependencies,"--module","observer="+str(modules[style])]
        run(compiler,"build",path,*bindings,"--emit-llvm",ir,"-o",app)
        run(app)
        objects=[]
        for binding in bindings[1::2]:
            name,archive=binding.split("=",1)
            obj=work/(style+"-"+name+"-audit.o")
            obj.write_bytes(subprocess.check_output(["ar","p",archive,"unit.o"]))
            run("objcopy","--redefine-sym","free=frame_audit_free",obj)
            objects.append(obj)
        audited=app.with_suffix(".audit")
        build_audit(run,compiler.parent.parent,ir,objects,1,audited)
        run(audited)
        digest=hashlib.sha256(native_text(app)).hexdigest()
        assert code.setdefault("two-owner-audit",digest)==digest
        releases[style]={"result":49,"watched":2,"releases_each":1}
    return {"cases":results,"native_text":code,"observer_sections":section_hashes,"release_audits":releases,"archive_members":members,"loose_producer_sources_removed":True}
