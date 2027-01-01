# SPDX-FileCopyrightText: 2026 Muhammad H. Ali
# SPDX-License-Identifier: MIT
"""Exercise module owners, checked factory commits and writable handler borrows."""
import hashlib
import json
import re
import subprocess


GLOBAL = """Vector<int32> values=new Vector<int32>();
int32 main() {
    values.push(3); BIND
    alias[0]=9; if (values[0]!=9) {return 1;}
    values.clear(); if (alias.size()!=0) {return 2;}
    alias.resize(4096); alias[4095]=7; alias=null; return values[4095]-7;
}
"""

FACTORY = """int32 drops=0;
exception Fault { Construction }
struct Obj { int32 id; void on_free(){drops=drops*10+this.id;} }
Obj make(bool fail) {
    Obj temp=new Obj(); temp.id=2;
    if(fail){raise Fault.Construction("failed");} return temp;
}
int32 test(bool fail) {
    Obj owner=new Obj(); owner.id=1; BIND
    try { int32 prefix=3; owner=make(fail); }
    catch(Fault.Construction e) {
        if (prior.id!=1 || owner.id!=1 || drops!=2) {return 19;}
        return 0;
    }
    if(owner.id!=2 || drops!=1){return 20;} return 0;
}
int32 main(){
    int32 a=test(false); if(a!=0 || drops!=12){return 1;}
    drops=0; int32 b=test(true); if(b!=0 || drops!=21){return 2;} return 0;
}
"""


def qualify_parity(run, compiler, sdk, work, modules, objects, template, audit):
    state_source = work / "module-state.clyth"
    state_source.write_text("Vector<int32> readings=new Vector<int32>();\nint32 original(){return readings[0];}\n")
    state = work / "state.cmod"
    run(compiler, "build-module", state_source, "--name", "state", "-o", state)
    results = {}
    texts = {}
    ir_calls = {}
    for style in ("implicit", "short", "full"):
        mode = "share" if style == "implicit" else "copy"

        def bind(kind, name, source):
            if style == "full":
                return f"view<{kind}> {name}={source};"
            prefix = "view " if style == "short" else ""
            return f"{kind} {name}={prefix}{source};"

        def check(label, source, reject=None, tracked=False, dependencies=modules):
            path = work / f"parity-{label}-{style}.clyth"
            path.write_text(f"module-semantics: {mode}-by-default\n" + source)
            binary, ir = path.with_suffix(""), path.with_suffix(".ll")
            result = run(compiler, "build", path, *dependencies, "--emit-llvm", ir, "-o", binary, reject=reject)
            if reject:
                path.with_suffix(".log").write_text(result.stderr + result.stdout)
                results[path.stem] = reject
                return
            run(binary)
            if tracked:
                instrumented = path.with_suffix(".audit")
                audit(run, sdk, ir, objects, 2, instrumented)
                run(instrumented)
            text = subprocess.check_output(["objcopy", "-O", "binary", "--only-section=.text", binary, "/dev/stdout"])
            digest = hashlib.sha256(text).hexdigest()
            assert texts.setdefault(label, digest) == digest, (label, style)
            results[path.stem] = digest
            if tracked:
                body = re.search(r"^define internal [^\n]+ @k\.result\.decode\([^\n]+\n(.*?)^}",
                                 ir.read_text(), re.M | re.S)[1]
                ir_calls[label] = sorted(re.findall(r"\bcall [^\n@]+@([\w.]+)\(", body))
                if label == "choose":
                    assert "phi ptr" in body

        global_src = GLOBAL.replace("BIND", bind("Vector<int32>", "alias", "values"))
        check("global", global_src)
        imported = "import state\nint32 main(){ " + bind("Vector<int32>", "v", "readings") + (
            " v.push(3); v[0]=9; return original()-9; }\n")
        check("imported-global", imported, dependencies=[*modules, "--module", f"state={state}"])
        check("global-replaced", global_src.replace("values.clear();", "values=new Vector<int32>();"),
              "cannot replace a module-lifetime owner")
        check("global-ended", global_src.replace("return values[4095]-7;", "return alias[4095]-7;"), "use after transfer or destruction")

        if style == "short":
            independent = "Vector<int32> values=new Vector<int32>();\nint32 main(){values.push(3); " + (
                "Vector<int32> other=values; other[0]=9; return values[0]-3;}\n")
            check("ordinary-global-copy", independent)

        factory = FACTORY.replace("BIND", bind("Obj", "prior", "owner"))
        check("factory", factory)
        ctor = factory.replace("int32 id; void on_free()", """int32 id; Vector<int32> data;
    constructor(bool fail) { this.data.push(7); if(fail){raise Fault.Construction("in constructor");} }
    void on_free()""")
        ctor = ctor.replace("new Obj();", "new Obj(false);").replace("Obj temp=new Obj(false);", "Obj temp=new Obj(fail);")
        ctor = ctor.replace('if(fail){raise Fault.Construction("failed");}', "")
        ctor = ctor.replace("owner.id!=1 || drops!=2", 'owner.id!=1 || drops!=0 || e.message!="in constructor"')
        check("constructor-rollback", ctor.replace("drops!=21){", "drops!=1){"))
        method = factory.replace("int32 test(bool fail)", "struct Factory { Obj build(bool fail){return make(fail);} }\nint32 test(bool fail)")
        method = method.replace("Obj owner=new Obj();", "Factory factory=new Factory(); Obj owner=new Obj();")
        check("method-factory", method.replace("owner=make(fail);", "owner=factory.build(fail);"))
        private = factory.replace("struct Obj {", "struct Obj { private int32 secret; int32 readSecret(){return this.secret;}")
        check("public-reader", private.replace("drops!=2) {return 19;", "drops!=2 || owner.readSecret()!=0) {return 19;"))
        check("private-writer", private.replace("if (prior.id!=1", "prior.secret=9; if (prior.id!=1"), "private field is inaccessible")
        continued = factory.replace("        return 0;\n    }", "    }").replace(
            "if(owner.id!=2 || drops!=1){return 20;} return 0;",
            "if(fail){return owner.id-1;} return owner.id-2;")
        check("factory-continuation", continued)
        committed = factory.replace("owner=make(fail); }",
            'owner=make(fail); raise Fault.Construction("committed"); }').replace(
            "    if(owner.id!=2 || drops!=1){return 20;} return 0;", "")
        if mode == "share":
            # A surviving name keeps the first object even on a successful
            # commit. The same exception can arrive before or after commit.
            retained = factory.replace("owner.id!=2 || drops!=1",
                                       "prior.id!=1 || owner.id!=2 || drops!=0")
            check("factory-retained", retained.replace("drops!=12", "drops!=21"))
            check("factory-throw-after-commit", committed.replace(
                "owner.id!=1 || drops!=2", "owner.id!=(2-expected) || drops!=2*expected").replace(
                "if (prior.id", "int32 expected=0; if(fail){expected=1;} if (prior.id").replace(
                "drops!=12", "drops!=21"))
        else:
            check("factory-stale", factory.replace("if(owner.id!=2", "if(prior.id!=2"), "CLY2101")
            check("factory-throw-after-commit", committed, "CLY2101")
        both = factory.replace("    try {", "    Obj other=new Obj(); other.id=3;\n    try {")
        both = both.replace("owner=make(fail);", "owner=make(false); other=make(fail);")
        both = both.replace("prior.id!=1 || owner.id!=1 || drops!=2", "other.id!=3 || owner.id!=2 || drops!=12")
        both = both.replace("if(owner.id!=2 || drops!=1)", "if(owner.id!=2 || other.id!=2 || drops!=13)")
        check("two-factory-commits", both.replace("drops!=12){", "drops!=1322){").replace("drops!=21){", "drops!=1232){"))

        def handler(statements, left, right):
            catches = """try { Guard temporary=new Guard(); relayPhase(rows,true); return 9; }
    catch (Phase.Early e) { BIND BODY }
    catch (Phase.Late e) { return 0; }"""
            source = template.replace("GUARD_ALIAS", bind("Guard", "alias", "owner"))
            source = source.replace("SAMPLE_ALIAS", bind("Sample", "first", "element"))
            return (source.replace("TRY", catches.replace("BIND", bind("Sample", "second", "first"))
                                   .replace("BODY", statements)).replace("EXPECTED_A", str(left))
                    .replace("EXPECTED_B", str(right)))

        allocate = "Sample spare=new Sample(); spare.value=7; "
        choose = "if (early) { second=spare; } "
        positive = allocate + choose + "return second.value;"
        check("choose", handler(positive, 7, 41), tracked=True)
        check("choose-explicit-else", handler(positive.replace("} return", "} else { second=first; } return"), 7, 41), tracked=True)
        check("inside-arm", handler(allocate + "if (early) { second=spare; consume(rows); } "
              "else { second=first; observe(rows); } return second.value;", 7, 41), tracked=True)
        check("inside-arm-stale", handler(allocate + "if (early) { second=first; consume(rows); } "
              "else { second=spare; } return second.value;", 0, 7), "CLY2101")
        check("only-surviving-read", handler(allocate + "if (early) { second=first; consume(rows); } "
              "else { second=spare; } if (!early) { return second.value; } return 0;", 0, 7), tracked=True)
        check("returning-arm", handler(allocate + "if (early) { second=first; consume(rows); return 3; } "
              "else { second=spare; } return second.value;", 3, 7), tracked=True)
        check("choose-direct", handler(allocate + "int32 result=0; if (early) { result=spare.value; } else { result=first.value; } return result;", 7, 41), tracked=True)
        check("unselected-clear", handler(allocate + choose + "if (early) { consume(rows); } return second.value;", 7, 41), tracked=True)
        check("selected-clear", handler(allocate + choose + "if (!early) { consume(rows); } return second.value;", 7, 41), "CLY2101")
        check("changed-flag", handler(allocate + choose + "early=true; if (early) { consume(rows); } return second.value;", 7, 41), "CLY2101")
        child = bind("Sample", "third", "second")
        check("derived-choice", handler(allocate + choose + child + " if (early) { consume(rows); } return third.value;", 7, 41), tracked=True)
        check("derived-stale", handler(allocate + choose + child + " if (!early) { consume(rows); } return third.value;", 7, 41), "CLY2101")
        check("store", handler("second.value=9; return rows[0].value;", 9, 9), tracked=True)
        check("store-direct", handler("first.value=9; return rows[0].value;", 9, 9), tracked=True)
        check("store-stale", handler("consume(rows); second.value=9; return 0;", 0, 0), "CLY2101")
        check("store-rhs-effect", handler("second.value=uncertain(); return 0;", 0, 0).replace("int32 decode(",
              "int32 uncertain(){monotonicNanos(); return 9;}\nint32 decode("), "CLY2101")
        # A normal mutable view permits a scalar store. The observing callback
        # interface separately requires a body verified to preserve the input.
        callback = handler("relayVisit(rows,inspect); return second.value;", 41, 41)
        check("observe", callback.replace("int32 decode(", "void inspect(view<Vector<Sample>> v){v.size();}\nint32 decode("), tracked=True)
        check("observer-write", callback.replace("int32 decode(", "void inspect(view<Vector<Sample>> v){v[0].value=9;}\nint32 decode("),
              "callback must preserve")
    assert ir_calls["choose"] == ir_calls["choose-direct"]
    assert texts["choose"] == texts["choose-direct"]
    assert texts["store"] == texts["store-direct"]
    (work / "parity-results.json").write_text(json.dumps({"cases": results, "text": texts, "calls": ir_calls}, indent=2) + "\n")
    print("Module borrows, factory rollback, branch selection and handler writes passed in all three spellings.")
