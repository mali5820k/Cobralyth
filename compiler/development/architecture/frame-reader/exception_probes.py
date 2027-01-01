# SPDX-FileCopyrightText: 2026 Muhammad H. Ali
# SPDX-License-Identifier: MIT
"""Compare caught borrow validity, destruction and actual callback dispatch."""
from pathlib import Path
import re
import subprocess

HERE = Path(__file__).resolve().parent

PROGRAM = """import samples
import phases
int32 drops=0;
int32 serial=0;
struct Guard { int32 value; int32 id;
    constructor() { serial=serial+1; this.id=serial; }
    void on_free() { drops=drops*10+this.id; }
}
exception Relay { Seen }
struct Pair { int32 first; int32 second; }
int32 right(view<Pair> p) { return p.second; }
void localPhase(view<Vector<Sample>> rows,bool early) { relayPhase(rows,early); }
void localVisit(view<Vector<Sample>> rows,void(view<Vector<Sample>>) action) { relayVisit(rows,action); }
void foreignCall(view<Vector<Sample>> rows) { monotonicNanos(); }
view<Sample> retainResult(view<Vector<Sample>> rows) { return rows[0]; }
int32 measured(view<Sample> row) { return row.value; }
int32 decode(bool early) {
    Guard owner=new Guard(); GUARD_ALIAS
    Vector<Sample> rows=new Vector<Sample>();
    rows.push(new Sample()); rows.push(new Sample());
    rows[0].value=41; rows[1].value=1;
    view<Sample> element=rows[0]; SAMPLE_ALIAS
    int32 sum=measured(first)+measured(rows[1]);
    if (selectScale(rows,false,observe)!=2 || selectScale(rows,true,observe)!=1) { return 8; }
    relayVisit(rows,observe);
    alias.value=first.value;
    if (sum!=42 || owner.value!=41) { return 9; }
    TRY
}
int32 main() {
    int32 a=decode(true); int32 b=decode(false);
    if (a!=EXPECTED_A || b!=EXPECTED_B || drops!=2143) { return 1; }
    return 0;
}
"""

TYPED = """try { relayPhase(rows,early); return 9; }
    catch (Phase.Early e) { int32 observed=first.value; return observed; }
    catch (Phase.Late e) { return cast<int32>(rows.size()); }"""
LOCAL = """try {
        if (early) { raise Phase.Early("before"); }
        consume(rows);
        raise Phase.Late("after");
    }
    catch (Phase.Early e) { return first.value; }
    catch (Phase.Late e) { return cast<int32>(rows.size()); }"""
PRESERVED = """try {
        if (early) { raise Phase.Early("one"); }
        relayVisit(rows,observe);
        raise Phase.Early("two");
    }
    catch (Phase.Early e) { return first.value; }"""
CALLBACK = """try { relayVisit(rows,stopVisit); return 9; }
    catch (Phase.Early e) { return first.value; }"""


def build_audit(run, sdk, ir, objects, calls, audited):
    # Audit the actual two Sample pointers before and after each
    # checked decode, including handlers that return via an early exit.
    llvm = ir.read_text()
    measured = r"(define internal [^\n]+ @k\.result\.measured\(ptr (%\w+)\) \{\n[^}]*?body:\n)"
    llvm, seen = re.subn(measured, r"\1  call void @frame_audit_watch(ptr \2)\n", llvm)
    assert seen == 1
    start = llvm.index("@k.result.main() {")
    tail, seen = re.subn(r"( = call [^\n]+ @k\.result\.decode\([^\n]*\)\n)",
                         r"\1  call void @frame_audit_done()\n", llvm[start:])
    assert seen == calls
    audited_ir = ir.with_suffix(".audit.ll")
    audited_ir.write_text((llvm[:start] + tail).replace("@free(", "@frame_audit_free(")
        + "\ndeclare void @frame_audit_watch(ptr)\ndeclare void @frame_audit_done()\n")
    lib = sdk / "lib"
    run(sdk / "libexec/zig-c.sh", "-Wno-override-module", audited_ir, lib / "platform.o",
        lib / "standard.o", *objects, HERE / "free-audit.c", lib / "allocator.o",
        "-Wl,--gc-sections", "-o", audited)


def qualify_edges(run, compiler, sdk, work, bindings, sample_object):
    module = work / "phases.cmod"
    run(compiler, "build-module", HERE / "phases.clyth", "--name", "phases", *bindings[:2], "-o", module)
    args = bindings[:2] + ["--module", f"phases={module}"]
    obj = work / "phases-audit.o"
    obj.write_bytes(subprocess.check_output(["ar", "p", module, "unit.o"]))
    run("objcopy", "--redefine-sym", "free=frame_audit_free", obj)
    for label, body, expected, rejected in [
        ("split-in-callee", TYPED, (41, 0), None),
        ("preserving-handler-helper", TYPED.replace("observed=first.value", "observed=readValue(first)"), (41, 0), None),
        ("nested-if", TYPED.replace("int32 observed=first.value; return observed;",
            "if (early) { if (first.value==41) { return readValue(first); } } return 0;"), (41, 0), None),
        ("nested-if-stale", TYPED.replace("return cast<int32>(rows.size());",
            "if (!early) { return first.value; } return 0;"), (), "CLY2101"),
        ("kill-return", TYPED.replace("int32 observed=first.value; return observed;",
            "if (!early) { consume(rows); return 0; } return first.value;"), (41, 0), None),
        ("complementary-predicate", TYPED.replace("relayPhase(rows,early)", "relayPhase(rows,true)").replace(
            "int32 observed=first.value; return observed;",
            "if (early) { consume(rows); } if (!early) { return first.value; } return 0;"), (0, 41), None),
        ("changed-predicate", TYPED.replace("int32 observed=first.value; return observed;",
            "if (early) { consume(rows); } early=false; if (!early) { return first.value; } return 0;"), (), "CLY2101"),
        ("handler-loop", TYPED.replace("int32 observed=first.value; return observed;",
            "int32 i=0; while (i<2) { i=i+1; if (i==1) { continue; } return first.value; } return 0;"), (41, 0), None),
        ("handler-backedge-stale", TYPED.replace("int32 observed=first.value; return observed;",
            "int32 i=0; while (i<2) { int32 v=first.value; i=i+1; consume(rows); continue; } return 0;"), (), "CLY2101"),
        ("handler-nested-try", TYPED.replace("int32 observed=first.value; return observed;",
            'try { raise Phase.Late("inner"); } catch (Phase.Late inner) { return first.value; }'), (41, 0), None),
        ("handler-nested-try-stale", TYPED.replace("int32 observed=first.value; return observed;",
            'try { consume(rows); raise Phase.Late("inner"); } catch (Phase.Late inner) { return first.value; }'), (), "CLY2101"),
        ("nested-dispatch", """try {
            try { relayPhase(rows,early); return 9; } catch (Phase.Late inner) { return cast<int32>(rows.size()); }
        } catch (Phase.Early e) { if (early) { return first.value; } return 9; }""", (41,0), None),
        ("nested-dispatch-stale", """try {
            try { relayPhase(rows,early); return 9; } catch (Phase.Early inner) { return 41; }
        } catch (Phase.Late e) { return first.value; }""", (), "CLY2101"),
        ("restored-callback", TYPED.replace("int32 observed=first.value; return observed;",
            "relayVisit(rows,observe); return first.value;"), (41,0), None),
        ("restored-callback-throws", TYPED.replace("int32 observed=first.value; return observed;",
            "try { relayVisit(rows,stopVisit); return 9; } catch (Phase.Early inner) { return first.value; }"), (41,0), None),
        ("translated-throw", """try {
            try { relayPhase(rows,early); return 9; }
            catch (Phase.Early inner) { raise Relay.Seen("early"); }
            catch (Phase.Late inner) { return 0; }
        } catch (Relay.Seen outer) { return first.value; }""", (41,0), None),
        ("translated-throw-cleared", """try {
            try { relayPhase(rows,early); return 9; }
            catch (Phase.Early inner) { consume(rows); raise Relay.Seen("cleared"); }
            catch (Phase.Late inner) { return 0; }
        } catch (Relay.Seen outer) { return first.value; }""", (), "CLY2101"),
        ("rethrow-after-returning-clear", """try {
            try { relayPhase(rows,early); return 9; }
            catch (Phase.Early inner) { if (!early) { consume(rows); return 0; } raise Relay.Seen("preserved"); }
            catch (Phase.Late inner) { return 0; }
        } catch (Relay.Seen outer) { return first.value; }""", (41,0), None),
        ("rethrow-after-joining-clear", """try {
            try { relayPhase(rows,early); return 9; }
            catch (Phase.Early inner) { if (early) { consume(rows); } raise Relay.Seen("mixed"); }
            catch (Phase.Late inner) { return 0; }
        } catch (Relay.Seen outer) { return first.value; }""", (), "CLY2101"),
        ("wrong-referent", TYPED.replace("observed=first.value", "observed=right(first)"), (), "CLY1101"),
        ("direct-clear", LOCAL.replace("consume(rows);", "rows.clear();"), (41,0), None),
        ("direct-clear-stale", LOCAL.replace("consume(rows);", "rows.clear();").replace(
            "cast<int32>(rows.size())", "first.value"), (), "CLY2101"),
        ("direct-clear-backedge", TYPED.replace("int32 observed=first.value; return observed;",
            "int32 i=0; while (i<2) { int32 v=first.value; i=i+1; rows.clear(); continue; } return 0;"), (), "CLY2101"),
        ("local-forward", TYPED.replace("relayPhase(rows,early)", "localPhase(rows,early)").replace(
            "int32 observed=first.value; return observed;", "localVisit(rows,observe); return readValue(first);"), (41,0), None),
        ("local-forward-stale", TYPED.replace("relayPhase(rows,early)", "localPhase(rows,early)").replace(
            "cast<int32>(rows.size())", "first.value"), (), "CLY2101"),
        ("unverified-native", CALLBACK.replace("stopVisit", "foreignCall"), (), "callback must preserve"),
        ("retaining-result", CALLBACK.replace("stopVisit", "retainResult"), (), "callback must preserve"),
        ("normal-clear", """try { earlyOrClear(rows,early); return cast<int32>(rows.size()); }
            catch (Phase.Early e) { return first.value; }""", (41, 0), None),
        ("normal-stale", """try { earlyOrClear(rows,early); return first.value; }
            catch (Phase.Early e) { return 0; }""", (), "CLY2101"),
        ("split-in-caller", LOCAL, (41, 0), None),
        ("both-preserve", PRESERVED, (41, 41), None),
        ("callback-throws", CALLBACK, (41, 41), None),
        ("first-matching-catch", TYPED[:TYPED.index("catch")] +
         "catch (Phase.Late e) { return 0; } catch (Phase e) { return first.value; }", (41, 0), None),
        ("stale-late", TYPED.replace("cast<int32>(rows.size())", "first.value"), (), "CLY2101"),
        ("same-type-mixed", LOCAL.replace('Phase.Late("after")', 'Phase.Early("after")'), (), "CLY2101"),
        ("unknown-callback-edge", PRESERVED.replace("relayVisit(rows,observe);", "consume(rows); relayVisit(rows,stopVisit);"), (), "CLY2101"),
        ("parent-mixed", TYPED[:TYPED.index("catch")] + "catch (Phase e) { return first.value; }", (), "CLY2101"),
        ("bad-callback", CALLBACK.replace("stopVisit", "consume"), (), "callback must preserve"),
    ]:
        sections = []
        for mode in ("share", "copy"):
            source = PROGRAM.replace("GUARD_ALIAS", "Guard alias=" + ("view " if mode == "copy" else "") + "owner;")
            source = source.replace("SAMPLE_ALIAS", "Sample first=" + ("view " if mode == "copy" else "") + "element;")
            source = source.replace("TRY", body.replace("try {", "try { Guard temporary=new Guard();", 1)).replace("EXPECTED_A", str((expected or [0, 0])[0]))
            source = source.replace("EXPECTED_B", str((expected or [0, 0])[1]))
            p = work / f"edges-{label}-{mode}.clyth"
            p.write_text(f"module-semantics: {mode}-by-default\n" + source)
            binary, ir = p.with_suffix(""), p.with_suffix(".ll")
            result = run(compiler, "build", p, *args, "--emit-llvm", ir, "-o", binary, reject=rejected)
            if rejected:
                log = result.stderr + result.stdout
                p.with_suffix(".log").write_text(log)
                if rejected == "CLY2101":
                    assert "'first'" in log and "Backing lifetime ended here." in log
                continue
            run(binary)
            if label=="split-in-callee":
                indexed = "Sample first=rows[0];" if mode=="share" else "Sample first=view rows[0];"
                projected = p.with_suffix(".projected.clyth")
                projected.write_text(p.read_text().replace("view<Sample> element=rows[0]; " +
                    ("Sample first=element;" if mode=="share" else "Sample first=view element;"), indexed))
                control = p.with_suffix(".typed.clyth")
                control.write_text(projected.read_text().replace(indexed, "view<Sample> first=rows[0];"))
                control_bin = work / f"typed-element-{mode}"
                run(compiler, "build", control, *args, "-o", control_bin)
                run(control_bin)
                output = work / f"projected-{mode}"
                run(compiler, "build", projected, *args, "-o", output)
                run(output)
            sections.append(subprocess.check_output(["objcopy", "-O", "binary", "--only-section=.text", binary, "/dev/stdout"]))
            audited = ir.with_suffix(".audit")
            build_audit(run, sdk, ir, [sample_object, obj], 2, audited)
            run(audited)
        if not rejected:
            assert sections[0] == sections[1], label
    print("Typed edges and synchronous preserving callbacks passed in both modes.")
    qualify_reborrows(run, compiler, sdk, work, args, [sample_object, obj])
    from parity_probes import qualify_parity
    qualify_parity(run, compiler, sdk, work, args, [sample_object, obj], PROGRAM, build_audit)
    from loop_probes import qualify_loops
    qualify_loops(run, compiler, work, args, PROGRAM)
    from composed_probes import qualify_composed, qualify_cleanup, qualify_multiple_bindings, qualify_call_location
    qualify_composed(run, compiler, work, args)
    qualify_cleanup(run, compiler, sdk, work)
    qualify_cleanup(run, compiler, sdk, work, paired=True)
    qualify_multiple_bindings(run, compiler, work)
    qualify_call_location(run, compiler, work)


def qualify_reborrows(run, compiler, sdk, work, args, objects):
    """Compare each reborrow with the direct read on the same throw edges."""
    from hashlib import sha256

    cases = [
        ("direct", "return first.value;", 41),
        ("alias", "BIND return second.value;", 41),
        ("end-first", "BIND first=null; return second.value;", 41),
        ("rebind-first", "BIND Sample spare=new Sample(); spare.value=7; first=spare; "
         "return first.value+second.value;", 48),
        ("inner-source", "BIND if (early) { INNER second=inner; first=null; } return second.value;", 41),
        ("fresh-target", "BIND Sample spare=new Sample(); spare.value=7; second=spare; "
         "rows.clear(); return second.value;", 7),
        ("fresh-view", "BIND Sample spare=new Sample(); spare.value=7; view<Sample> fresh=spare; "
         "second=fresh; fresh=null; rows.clear(); return second.value;", 7),
        ("fresh-view-stale", "BIND Sample spare=new Sample(); view<Sample> fresh=spare; "
         "second=fresh; spare=new Sample(); return second.value;", "CLY2101"),
        ("fresh-source-cleared", "BIND Sample spare=new Sample(); spare.value=7; view<Sample> fresh=spare; "
         "second=fresh; spare=null; return second.value;", "CLY2101"),
        ("revive-name", "BIND second=null; second=first; return second.value;", 41),
        ("conditional-read", "BIND if (early) { consume(rows); } if (!early) { return second.value; } return 0;", 0),
        ("conditional-stale", "BIND if (early) { consume(rows); } if (early) { return second.value; } return 0;", "CLY2101"),
        ("reborrow-backedge", "int32 i=0; while (i<2) { BIND i=i+1; consume(rows); } return 0;", "CLY2101"),
        ("preserving-call", "BIND relayVisit(rows,observe); return readValue(second);", 41),
        ("cleared", "BIND rows.clear(); return second.value;", "CLY2101"),
        ("owner-replaced", "Sample spare=new Sample(); first=spare; BIND spare=new Sample(); "
         "return second.value;", "CLY2101"),
        ("owner-dropped", "Sample spare=new Sample(); spare.value=7; first=spare; BIND spare=null; "
         "return second.value;", "CLY2101"),
        ("only-reborrow", "Sample spare=new Sample(); spare.value=7; first=spare; BIND first=null; "
         "spare=null; return second.value;", "CLY2101"),
        ("old-generation", "BIND Sample spare=new Sample(); first=spare; consume(rows); "
         "return second.value;", "CLY2101"),
        ("stale-source", "consume(rows); BIND return second.value;", "CLY2101"),
        ("sibling", "BIND return second.value;", 0),
        ("sibling-stale", "BIND return second.value;", "CLY2101"),
        ("mixed-throws", "BIND return second.value;", "CLY2101"),
        ("escape", "BIND return second;", "CLY2103"),
    ]
    code = {}
    for style, mode, declaration in (
            ("implicit", "share", "Sample NAME=SOURCE;"),
            ("short", "copy", "Sample NAME=view SOURCE;"),
            ("full", "copy", "view<Sample> NAME=SOURCE;")):
        def bind(name, source):
            return declaration.replace("NAME", name).replace("SOURCE", source)
        for label, statements, expected in cases:
            if mode=="share" and label in ("owner-dropped", "only-reborrow", "fresh-source-cleared"):
                expected=7  # The handler still holds a whole-object alias.
            statements = statements.replace("BIND", bind("second", "first")).replace("INNER", bind("inner", "first"))
            body = TYPED.replace("int32 observed=first.value; return observed;", statements)
            later = 0
            if label.startswith("conditional-"):
                body = body.replace("relayPhase(rows,early)", "relayPhase(rows,true)")
                later = 41
            if label.startswith("sibling"):
                later = 41
                dispatch = ('if (owner.value==41) { raise Relay.Seen("sibling"); } '
                            'consume(rows); raise Phase.Late("cleared");')
                if label == "sibling-stale":
                    dispatch = ('if (owner.value!=41) { raise Phase.Late("other"); } '
                                'consume(rows); raise Relay.Seen("cleared");')
                body = """try {
                    if (early) { raise Phase.Early("before"); }
                    DISPATCH
                }
                catch (Phase.Early e) { Sample spare=new Sample(); first=spare; return first.value; }
                catch (Relay.Seen e) { BODY }
                catch (Phase.Late e) { return 0; }""".replace("DISPATCH", dispatch).replace("BODY", statements)
            if label == "mixed-throws":
                body = LOCAL.replace('Phase.Late("after")', 'Phase.Early("after")').replace("return first.value;", statements)
            source = PROGRAM.replace("GUARD_ALIAS", bind("alias", "owner").replace("Sample", "Guard"))
            source = source.replace("SAMPLE_ALIAS", bind("first", "element"))
            source = source.replace("TRY", body.replace("try {", "try { Guard temporary=new Guard();", 1))
            source = source.replace("EXPECTED_A", str(expected if isinstance(expected, int) else 0)).replace("EXPECTED_B", str(later))
            if label == "escape":
                # Both return expressions are well typed. The element belongs to
                # the local rows. Returning a parameter on other exits is legal.
                source = source[:source.index("int32 decode")] + """
view<Sample> escaping(view<Sample> fallback,bool early) {
    Vector<Sample> rows=new Vector<Sample>(); rows.push(new Sample());
    FIRST
    try { relayPhase(rows,early); return fallback; }
    catch (Phase.Early e) { BODY }
    catch (Phase.Late e) { return fallback; }
}
int32 main() { Sample s=new Sample(); view<Sample> r=escaping(s,true); return r.value; }
""".replace("FIRST", bind("first", "rows[0]")).replace("BODY", statements)
            path = work / f"reborrow-{label}-{style}.clyth"
            path.write_text(f"module-semantics: {mode}-by-default\n" + source)
            binary, ir = path.with_suffix(""), path.with_suffix(".ll")
            reject = expected if isinstance(expected, str) else None
            result = run(compiler, "build", path, *args, "--emit-llvm", ir, "-o", binary, reject=reject)
            if reject:
                log = result.stderr + result.stdout
                path.with_suffix(".log").write_text(log)
                if reject == "CLY2101":
                    name = "first" if label in ("mixed-throws", "stale-source", "reborrow-backedge", "sibling-stale") else "second"
                    assert f"'{name}'" in log and "Backing lifetime ended here." in log, log
                continue
            run(binary)
            audit = path.with_suffix(".audit")
            build_audit(run, sdk, ir, objects, 2, audit)
            run(audit)
            text = subprocess.check_output(["objcopy", "-O", "binary", "--only-section=.text", binary, "/dev/stdout"])
            digest = sha256(text).hexdigest()
            assert code.setdefault(label, digest) == digest, (label, style)
            if label == "alias":
                assert digest == code["direct"], "reborrow changed native instructions"
    print("Handler reborrows passed across all three spellings, including cleanup and direct-read native code.")
