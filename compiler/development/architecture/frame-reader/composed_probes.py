# SPDX-FileCopyrightText: 2026 Muhammad H. Ali
# SPDX-License-Identifier: MIT
"""Nested loops, copied captures and exception paths, checked against object identity."""
from dataclasses import dataclass
from hashlib import sha256
from itertools import product
import json

from borrow_probes import native_text

RECORDS = """struct Row { int32 value; }
struct Box : Protocols(Copyable<Box>) {
    view<Row> row;
    constructor(view<Row> source) { this.row=source; }
    Box deepCopy() { return new Box(this.row); }
}
"""
INITIAL = """Row a=new Row(); Row b=new Row(); a.value=3; b.value=7;
    SELECTED Box held=new Box(a); int32 i=0; int32 sum=0;"""
CHOOSE = "if(flag){selected=a;}else{selected=b;}"
OTHER = "if(flag){selected=b;}else{selected=a;}"
REPLACE = "if(flag){b=new Row(); b.value=7;}else{a=new Row(); a.value=3;}"
INPUTS = tuple(product((False, True), (0, 1, 2, 5), (0, 1, 2, 4)))


@dataclass
class Cell:
    value: int
    live: bool = True


class Expired(Exception):
    """An independently reachable read from a destroyed allocation."""


def reference(flag, outer, inner, swap, flip, read, exit_kind):
    owners = [Cell(3), Cell(7)]
    held = owners[0]
    total = 0
    for i in range(outer):
        for j in range(inner):
            index = int(not flag) ^ swap
            saved = owners[index]
            held = owners[1-index]
            if flip:
                flag = not flag
            kill = int(flag)
            owners[kill].live = False
            owners[kill] = Cell((3, 7)[kill])
            if read == "repaired":
                held = owners[kill]
            target = saved if read == "saved" else held
            if not target.live:
                raise Expired
            target.value += 1
            total += target.value
            if not flip:
                flag = not flag
            if j == 0:
                continue
            if exit_kind == "return":
                return total
            break
        if i == 2:
            break
    return total + owners[0].value*10 + owners[1].value


def entry(checks):
    out = ["int32 main() {"]
    for index, (args, want) in enumerate(checks, 1):
        actuals = ",".join(str(a).lower() for a in args)
        out.append(f"    if(choose({actuals})!={want}){{return {index};}}")
    return "\n".join(out + ["    return 0;", "}"])


def generated_cases():
    for swap, flip, read in product((0, 1), (False, True), ("saved", "holder", "repaired")):
        exit_kind = "return" if swap else "break"
        label = f"order-{swap}-flip-{int(flip)}-{read}"
        target = "copied.row" if read == "saved" else "held.row"
        text = "\n".join((
            RECORDS, "int32 choose(bool flag,int32 n,int32 m){", INITIAL,
            "while(i<n){int32 j=0; while(j<m){",
            OTHER if swap else CHOOSE, "held.row=selected; Box copied=held.deepCopy();",
            CHOOSE if swap else OTHER, "held.row=selected;",
            "flag=!flag;" if flip else "", REPLACE,
            OTHER+" held.row=selected;" if read == "repaired" else "",
            f"{target}.value={target}.value+1; sum=sum+{target}.value;",
            "" if flip else "flag=!flag;", "j=j+1; if(j==1){continue;}",
            "return sum;" if exit_kind == "return" else "break;",
            "} i=i+1; if(i==3){break;} } return sum+a.value*10+b.value;}",
        ))
        checks = []
        witness = None
        for args in INPUTS:
            try:
                checks.append((args, reference(*args, swap, flip, read, exit_kind)))
            except Expired:
                witness = args
                break
        if witness is not None:
            # Compile the reachable stale input, without executing an invalid program.
            yield label, text+entry([(witness, 0)]), "CLY2101", {"stale_input": witness}
        else:
            yield label, text+entry(checks), None, {"checked_inputs": len(checks)}


def bind(style, kind, name, rhs):
    if style == "full":
        return f"view<{kind}> {name}={rhs};"
    prefix = "view " if style == "short" else ""
    return f"{kind} {name}={prefix}{rhs};"


def inline_cases():
    choose = RECORDS + "int32 choose(bool flag,int32 n){\n" + INITIAL
    carry = choose + """
    while(i<n){ int32 j=0; while(j<2){
        sum=sum+held.row.value;
        if(flag){selected=a; b=new Row(); b.value=7;}
        else{selected=b; a=new Row(); a.value=3;}
        held.row=selected; flag=!flag; j=j+1; if(j==1){continue;} break;
    } i=i+1; }
    return sum+held.row.value;
}
"""
    calls = entry([((False, 0), 3), ((True, 1), 13), ((False, 2), 23)])
    yield "carry-record", carry+calls, None
    yield "carry-stale-backedge", carry.replace("flag=!flag;", "if(flag){a=new Row();} flag=!flag;")+calls, "CLY2101"
    yield "escape-record", (carry.replace("int32 choose", "Box choose").replace(
        "return sum+held.row.value;", "return held.deepCopy();")
        + "int32 main(){Box escaped=choose(false,2); return escaped.row.value;}"), "outlives"
    typed = "exception Phase { Before, After }\n" + choose + """
    while(i<n) {
        if(flag){selected=a;}else{selected=b;} held.row=selected;
        try {
            if(i==1){raise Phase.Before("before");}
            if(flag){a=new Row(); a.value=3;}else{b=new Row(); b.value=7;}
            raise Phase.After("after");
        }
        catch(Phase.Before before){return held.row.value;}
        catch(Phase.After after){i=i+1; continue;}
    }
    return 0;
}
""" + entry([((True, 0), 0), ((False, 1), 0), ((True, 2), 3), ((False, 2), 7)])
    yield "caught-before", typed, None
    yield "caught-direct", typed.replace("return held.row.value;", "return selected.value;"), None
    yield "same-catch-after", typed.replace('raise Phase.After("after")', 'raise Phase.Before("after")'), "CLY2101"
    yield "catch-all-after", typed.replace("catch(Phase.Before before)", "catch(Exception before)"), "CLY2101"
    direct = choose + """
    while(i<n){if(flag){selected=a;}else{selected=b;} held.row=selected; i=i+1;}
    Box saved=new Box(selected);
    saved.row.value=19; return a.value*10+b.value;
}
"""
    outputs = entry([((False, 0), 197), ((False, 2), 49), ((True, 2), 197)])
    yield "constructor-snapshot", direct+outputs, None
    # Explicit copying duplicates this one-field wrapper while borrowing the same Row.
    yield "copied-wrapper", direct.replace("new Box(selected)", "held.deepCopy()")+outputs, None
    yield "unverified-copy", direct.replace("new Box(selected)", "held.deepCopy()").replace(
        "return new Box(this.row);", "Box local=new Box(this.row); return local;")+outputs, "verified"


    rebind = choose + """
    while(i<n){ int32 j=0; while(j<2){
        CHOOSE held.row=selected; SAMPLE AGAIN sample=null;
        OTHER held.row=selected; REPLACE
        again.value=again.value+1; sum=sum+again.value;
        j=j+1; if(j==1){continue;} break;
    } i=i+1;}
    return sum;
}
""".replace("CHOOSE", CHOOSE).replace("OTHER", OTHER).replace("REPLACE", REPLACE)
    checks = entry([((True, 0), 0), ((True, 1), 9), ((False, 2), 38)])
    yield "extracted-sibling", rebind+checks, None
    yield "extracted-stale", rebind.replace(REPLACE, REPLACE.replace("if(flag)", "if(!flag)"))+checks, "CLY2101"
    for exit_code, label in (
        ("b=null; return saved.row.value;", "direct"),
        ("Vector<Box> list=new Vector<Box>(); list.push(saved.deepCopy()); b=null; return list[0].row.value;", "directory"),
        ("view<Box> sibling=saved; Box clone=sibling.deepCopy(); b=null; clone.row.value=0; return 0;", "sibling"),
    ):
        yield "stale-"+label, direct.replace(
            "saved.row.value=19; return a.value*10+b.value;", exit_code)+outputs, "CLY2101"
    factory = """exception Stop { Failed }
struct Row { int32 value; }
Row make(bool stop){
    Row fresh=new Row(); fresh.value=23;
    if(stop){raise Stop.Failed("original");} return fresh;
}
"""
    committed = choose.replace("struct Row { int32 value; }", factory) + """
    while(i<n){if(flag){selected=a;}else{selected=b;} held.row=selected; i=i+1;}
    try {a=make(flag);} catch(Stop.Failed e){return held.row.value;}
    return a.value;
}
"""
    checks = entry([((False, 2), 23), ((False, 0), 23), ((True, 0), 3), ((True, 2), 3)])
    yield "factory-original-on-throw", committed+checks, None
    yield "factory-old-after-commit", committed.replace("    return a.value;", "    return held.row.value;")+checks, "CLY2101"
    yield "factory-throw-after-commit", committed.replace("a=make(flag);", 'a=make(flag); raise Stop.Failed("committed");').replace("    return a.value;", "")+checks, "CLY2101"
    yield "factory-unknown-effects", committed.replace("fresh.value=23;", "fresh.value=23; monotonicNanos();")+checks, "CLY2101"



MEMBERS = """import samples
import phases
struct Box { view<Sample> row; constructor(view<Sample> r){this.row=r;} }
int32 choose(bool flag,int32 n) {
    Vector<Sample> rows=new Vector<Sample>(); rows.push(new Sample()); rows[0].value=3;
    Vector<Sample> spare=new Vector<Sample>(); spare.push(new Sample()); spare[0].value=7;
    FIRST SECOND ELEMENT Box held=new Box(a);
    int32 i=0; while(TEST){if(flag){selected=a;}else{selected=b;} held.row=selected;
        i=i+1; EXIT}
    OUTCOME
}
"""


def member_cases():
    outcome = "relayVisit(rows,observe); return held.row.value;"
    checks = entry([((False, 0), 3), ((True, 2), 3), ((False, 2), 7)])
    loop = MEMBERS.replace("TEST", "i<n").replace("EXIT", "")
    yield "imported-observer", loop.replace("OUTCOME", outcome)+checks, None
    yield "callback-violates", loop.replace("OUTCOME", outcome.replace("observe", "consume"))+checks, "callback"
    yield "cleared-element", loop.replace("OUTCOME", outcome.replace("relayVisit(rows,observe)", "consume(rows)"))+checks, "CLY2101"
    unselected = "if(flag){consume(spare);}else{consume(rows);} return held.row.value;"
    yield "zero-trip-stale", loop.replace("OUTCOME", unselected)+checks, "CLY2101"
    once = MEMBERS.replace("TEST", "true").replace("EXIT", "if(i>=n){break;}")
    yield "unselected-directory", once.replace("OUTCOME", unselected)+entry([((True, 0), 3), ((False, 3), 7)]), None
    caught = """try { relayPhase(rows,flag); return 9; }
        catch(Phase.Early e){return held.row.value;}
        catch(Phase.Late e){return cast<int32>(rows.size());}"""
    yield "callee-early", once.replace("OUTCOME", caught)+entry([((True, 0), 3), ((False, 3), 0)]), None
    yield "callee-late-stale", once.replace("OUTCOME", caught).replace("selected=b;", "selected=a;").replace(
        "return cast<int32>(rows.size());", "return held.row.value;")+checks, "CLY2101"


def qualify_composed(run, compiler, work, deps):
    output = {}
    def check(label, style, source, diagnostic, info, bindings):
        decls = {"SELECTED": ("Row", "selected", "a"), "FIRST": ("Sample", "a", "firstSample(rows)"),
                 "SECOND": ("Sample", "b", "spare[0]"), "ELEMENT": ("Sample", "selected", "a"),
                 "SAMPLE": ("Row", "sample", "held.row"), "AGAIN": ("Row", "again", "sample")}
        for tag, args in decls.items():
            source = source.replace(tag, bind(style, *args))
        mode = "share" if style == "implicit" else "copy"
        path = work / f"composed-{label}-{style}.clyth"
        path.write_text(f"module-semantics: {mode}-by-default\n" + source)
        binary = path.with_suffix("")
        result = run(compiler, "build", path, *bindings, "-o", binary, reject=diagnostic)
        if diagnostic:
            if diagnostic == "CLY2101":
                assert "Backing lifetime ended here." in result.stderr, result.stderr
            path.with_suffix(".log").write_text(result.stderr)
            return {"reject": diagnostic, **info}
        run(binary)
        return {"text_sha256": sha256(native_text(binary)).hexdigest(), **info}

    cases = [(label, code, reason, meta, ()) for label, code, reason, meta in generated_cases()]
    cases.extend((label, code, reason, {}, ()) for label, code, reason in inline_cases())
    cases.extend((label, code, reason, {}, deps) for label, code, reason in member_cases())
    for label, code, reason, meta, bindings in cases:
        for style in ("implicit", "short", "full"):
            observed = check(label, style, code, reason, meta, bindings)
            assert output.setdefault(label, observed) == observed, (label, style)
    (work / "composed-results.json").write_text(json.dumps(output, indent=2)+"\n")
    print(f"{len(output)} nested-loop, record and cross-module cases agreed in all three spellings.")

def qualify_cleanup(run, compiler, sdk, work, *, paired=False):
    import os
    from pathlib import Path
    import re
    import subprocess

    program = RECORDS + """exception Stop { Done }
int32 choose(bool flag,int32 path){
    INIT
    while(i<2){ int32 j=0; while(j<2){
        if(flag){selected=a;}else{selected=b;}
        held.row=selected; Box saved=held.deepCopy();
        if(flag){b=new Row(); b.value=7;}else{a=new Row(); a.value=3;}
        sum=sum+saved.row.value; flag=!flag; j=j+1;
        if(path==1){return sum;}
        if(j==1){continue;}
        if(path==2){raise Stop.Done("done");}
        break;
    } i=i+1;}
    return sum;
}
int32 main(){
    try {
        int32 value=choose(true,PATH);
        if(value!=EXPECTED){return 1;}
        emitByte(78); return 0;
    } catch(Stop.Done e){
        if(e.message!="done"){return 2;} emitByte(85); return 0;
    } catch(Exception.RuntimeException.NativeFailure e){emitByte(70); return 0;}
}
""".replace("INIT", INITIAL)
    family = "composed"
    if paired:
        family = "multiple"
        program = program.replace("SELECTED Box", "SELECTED SECOND Box").replace(
            "held.row=selected; Box saved", "second=selected; held.row=second; Box saved").replace(
            "if(flag){b=new Row();", "if(flag){selected=b;}else{selected=a;} if(flag){b=new Row();").replace(
            "sum=sum+saved.row.value;", "if(saved.row.value!=second.value){return 99;} sum=sum+second.value;")
    evidence = {}
    lib = sdk / "lib"
    for path, expected, attempts, signal in ((0, 20, 6, "N"), (1, 3, 3, "N"), (2, 0, 4, "U")):
        for style in ("implicit", "short", "full"):
            mode = "share" if style == "implicit" else "copy"
            src = work / f"cleanup-{family}-{path}-{style}.clyth"
            src.write_text(f"module-semantics: {mode}-by-default\n"+program.replace(
                "SELECTED", bind(style, "Row", "selected", "a")).replace("SECOND", bind(style, "Row", "second", "a")).replace("PATH", str(path)).replace("EXPECTED", str(expected)))
            ir = src.with_suffix(".ll")
            app = src.with_suffix("")
            run(compiler, "build", src, "--emit-llvm", ir, "-o", app)
            assert run(app).stdout == signal
            text = ir.read_text()
            match = re.search(r"^define internal [^\n]+ @k\.result\.choose\([^\n]+\n.*?^}", text, re.M | re.S)
            assert match
            body = match[0]
            assert body.count("@malloc(") == 4 and "@free(" in body
            instrumented = body.replace("@malloc(", "@composed_allocate(").replace("@free(", "@composed_free(")
            counted = ir.with_suffix(".audit.ll")
            counted.write_text(text[:match.start()]+instrumented+text[match.end():]+
                               "\ndeclare ptr @composed_allocate(i64)\ndeclare void @composed_free(ptr)\n")
            audited = app.with_suffix(".audit")
            run(sdk/"libexec/zig-c.sh", "-Wno-override-module", counted, lib/"platform.o", lib/"standard.o",
                Path(__file__).with_name("composed-audit.c"), lib/"allocator.o", "-Wl,--gc-sections", "-o", audited)
            for fail in range(attempts+1):
                result = subprocess.run([audited], check=True, capture_output=True, text=True, timeout=10,
                                        env=dict(os.environ, CLYTH_TEST_FAIL_AT=str(fail)))
                count = fail-1 if fail else attempts
                assert result.stdout == ("F" if fail else signal), (path, style, fail, result)
                assert result.stderr == f"{fail or attempts} attempts, {count} acquired, {count} freed\n", result.stderr
                evidence[f"{path}/{style}/{fail}"] = result.stderr.strip()
    (work/f"{family}-cleanup.json").write_text(json.dumps(evidence, indent=2)+"\n")
    print(f"{len(evidence)} native allocation audits passed on normal return, early return and unwind.")


def qualify_multiple_bindings(run, compiler, work):
    """Check independent identities, including paths that return to the loop header."""
    split = "first=b; a=new Row(); a.value=3;"
    correlated = ("if(flag){first=a; second=a; b=new Row(); b.value=7;}"
                  "else{first=b; second=b; a=new Row(); a.value=3;}")
    carry = "total=total+first.value*10+second.value; " + correlated + " i=i+1; continue;"
    snapshot = "first=b; second=first; first=a; a=new Row(); a.value=3;"
    three = "first=a; second=b; third=second; second=a; a=new Row(); a.value=3;"
    # Expected results are for true/one, false/one, true/three and false/three.
    # All cases also exercise the zero-trip path with its original bindings.
    cases = [
        ("one-control", correlated.replace(" second=a;", "").replace(" second=b;", "") +
         " total=total+first.value+first.value;", (6, 14, 18, 42), ""),
        ("unselected", correlated + " total=total+first.value+second.value;", (6, 14, 18, 42), ""),
        ("split-live", split + " first.value=first.value+1; total=total+b.value;", (8, 8, 27, 27), ""),
        ("split-stale", split + " total=total+second.value;", None, "second"),
        ("mirror-live", split.replace("first=b", "second=b") + " total=total+second.value;", (7, 7, 21, 21), ""),
        ("mirror-stale", split.replace("first=b", "second=b") + " total=total+first.value;", None, "first"),
        ("snapshot-live", snapshot + " total=total+second.value;", (7, 7, 21, 21), ""),
        ("snapshot-stale", snapshot + " total=total+first.value;", None, "first"),
        ("repair", split + " second=a; total=total+second.value+first.value;", (10, 10, 30, 30), ""),
        ("three", three + " total=total+third.value;", (7, 7, 21, 21), ""),
        ("three-stale", three + " total=total+second.value;", None, "second"),
        ("continue", carry, (33, 33, 99, 187), ""),
        ("continue-distinct", "total=total+first.value*10+second.value; "
         "if(flag){first=b; second=a;}else{first=a; second=b;} i=i+1; continue;",
         (33, 33, 179, 107), ""),
        ("continue-stale", carry.replace("first=a; second=a;", "first=a; second=b;"), None, "second"),
        ("post-break", correlated + " if(i==1){break;}", (6, 14, 6, 14), ""),
    ]
    evidence = {}
    for label, body, expected, stale in cases:
        for style in ("implicit", "short", "full"):
            names = ["first"] if label == "one-control" else ["first", "second"]
            if label.startswith("three"):
                names.append("third")
            declarations = " ".join(bind(style, "Row", name, "a") for name in names)
            end = "return first.value+second.value;" if label == "post-break" else "return total;"
            zero = 6 if label == "post-break" else 0
            modes = "share" if style == "implicit" else "copy"
            source = f"""module-semantics: {modes}-by-default
struct Row {{ int32 value; }}
int32 sample(bool flag,int32 n){{
    Row a=new Row(); a.value=3; Row b=new Row(); b.value=7;
    {declarations}
    int32 total=0; int32 i=0;
    while(i<n){{
        {body}
        {"" if "continue;" in body else "i=i+1;"}
    }}
    {end}
}}
"""
            checks = [(True, 0, zero), (False, 0, zero)]
            checks.extend((flag, trips, val) for (flag, trips), val in
                          zip(((True, 1), (False, 1), (True, 3), (False, 3)), expected or (0,)*4))
            source += "int32 main(){\n" + "".join(
                f"    if(sample({str(flag).lower()},{n})!={val}){{return {idx};}}\n"
                for idx, (flag, n, val) in enumerate(checks, 1)) + "    return 0;\n}\n"
            path = work / f"multiple-{label}-{style}.clyth"
            path.write_text(source)
            exe = path.with_suffix("")
            result = run(compiler, "build", path, "--emit-llvm", path.with_suffix(".ll"),
                         "-o", exe, reject="CLY2101" if stale else None)
            if stale:
                assert f"'{stale}' refers to an object that no longer exists" in result.stderr, result.stderr
                assert "Backing lifetime ended here." in result.stderr
                path.with_suffix(".log").write_text(result.stderr)
                observation = {"rejected_read": stale}
            else:
                run(exe)
                observation = {"expected": [val for _, _, val in checks],
                               "text": sha256(native_text(exe)).hexdigest()}
            assert evidence.setdefault(label, observation) == observation, (label, style)
    (work / "multiple-results.json").write_text(json.dumps(evidence, indent=2) + "\n")
    print(f"{len(evidence)} independent loop-binding cases passed in all three spellings.")


def qualify_call_location(run, compiler, work):
    """Report the borrowed argument even when its backing is checked after parsing it."""
    module = work / "record_reader.cmod"
    leaf = work / "record_reader.clyth"
    leaf.write_text(RECORDS + "int32 listed(view<Box> input){return input.row.value;}\n")
    run(compiler, "build-module", leaf, "--name", "record_reader", "-o", module)
    for style in ("implicit", "short", "full"):
        mode = "share" if style == "implicit" else "copy"
        base = f"""module-semantics: {mode}-by-default
import record_reader
int32 choose(bool flag,int32 n){{
    Row a=new Row(); a.value=3; Row b=new Row(); b.value=7;
    {bind(style, "Row", "selected", "a")} Box held=new Box(a);
    int32 i=0; while(i<n){{
        if(flag){{selected=a;}}else{{selected=b;}} held.row=selected; i=i+1;
    }}
    Box snapshot=held.deepCopy();
    CHANGE
    return listed(snapshot);
}}
"""
        for stale in (False, True):
            src = work / f"record-call-{style}-{'stale' if stale else 'live'}.clyth"
            program = base.replace("CHANGE", "a=null;" if stale else "")
            src.write_text(program + entry([((True, 0), 3), ((False, 2), 7)]))
            exe = src.with_suffix("")
            result = run(compiler, "build", src, "--module", f"record_reader={module}", "-o", exe,
                         reject="CLY2101" if stale else None)
            if stale:
                lines = program.splitlines()
                row = next(i for i, line in enumerate(lines) if "return listed(" in line)
                location = f"{src.name}:{row+1}:{lines[row].index('snapshot')+1}"
                assert location in result.stderr and "'snapshot' refers to" in result.stderr, result.stderr
                src.with_suffix(".log").write_text(result.stderr)
            else:
                run(exe)
