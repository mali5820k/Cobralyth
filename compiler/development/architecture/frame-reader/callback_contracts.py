# SPDX-FileCopyrightText: 2026 Muhammad H. Ali
# SPDX-License-Identifier: MIT
"""Verify element lifetime across a synchronous call in separately compiled code."""
import hashlib
import json
import os
from pathlib import Path
import platform
import re
import subprocess
import sys

from borrow_probes import native_text
from exception_probes import build_audit

V = "view<Vector<Reading>>"
OBSERVER = f"void({V},{V})"
F = OBSERVER+" preserves_backing"
RIGHT = f"void({V},may_clear {V})"
BOTH = f"void(may_clear {V},may_clear {V})"
TYPES = """struct Reading { int32 value; int32 seen; }
exception VisitError { Stopped, Late }
"""
ACTIONS = f"""import readings
void observePair({V} left,{V} right) {{ left.size(); right.size(); }}
void readOnly({V} left,{V} right,{OBSERVER} visitor) {{ visitor(left,right); }}
void mark({V} left,{V} right) {{ left.size(); right[0].seen=7; }}
void stop({V} left,{V} right) {{ mark(left,right); raise VisitError.Stopped("stopped"); }}
void eraseRight({V} left,{V} right) {{ left.size(); right.clear(); }}
void eraseBoth({V} left,{V} right) {{ left.clear(); right.clear(); }}
void eraseThenStop({V} left,{V} right) {{ eraseRight(left,right); raise VisitError.Stopped("cleared"); }}
void chooseMark({V} left,{V} right) {{
    if (left[0].value==41) {{ mark(left,right); }} else {{ mark(right,left); }}
}}
void conditionalErase({V} left,{V} right) {{
    if (left.size()>0) {{ if (left[0].value==41) {{ right.clear(); }} else {{ right.size(); }} }}
}}
void chooseStop({V} left,{V} right) {{
    if (left[0].value==5) {{ stop(left,right); }} else {{ mark(right,left); }}
}}
void unknownArm({V} left,{V} right) {{
    if (left[0].value==41) {{ right[0].seen=4; }} else {{ monotonicNanos(); }}
}}
void unproved({V} left,{V} right) {{ monotonicNanos(); }}
void clearOne({V} rows) {{ rows.clear(); }}
void markOne({V} rows) {{ rows[0].seen=7; }}
void earlyOrErase({V} left,{V} right) {{
    if (left.size()>0) {{ raise VisitError.Stopped("before"); }}
    right.clear();
}}
void clearInOrder({V} left,{V} right) {{
    left.clear();
    if (right.size()==0) {{ raise VisitError.Stopped("empty"); }}
    if (right[0].value==5) {{ raise VisitError.Stopped("five"); }}
    right.clear();
}}
void clearEitherThenThrow({V} left,{V} right) {{
    if (left[0].value==41) {{ right.clear(); raise VisitError.Stopped("right"); }}
    left.clear(); raise VisitError.Stopped("left");
}}
void stopOrClearBoth({V} left,{V} right) {{
    if (left.size()>0) {{ raise VisitError.Stopped("before"); }}
    left.clear(); right.clear();
}}
void sameTypeTwice({V} left,{V} right) {{
    if (left[0].value==41) {{ raise VisitError.Stopped("early"); }}
    right.clear(); raise VisitError.Stopped("late");
}}
void splitType({V} left,{V} right) {{
    if (left[0].value==41) {{ right.clear(); raise VisitError.Late("after"); }}
    else {{ raise VisitError.Stopped("before"); }}
}}
void outOfRange({V} left,{V} right) {{ right[1].seen=7; }}
void visitOne({V} rows,void({V}) preserves_backing action) {{ action(rows); }}
void rightVisit({V} left,{V} right,{RIGHT} cb) {{ cb(left,right); }}
void bothVisit({V} left,{V} right,{BOTH} cb) {{ cb(left,right); }}
void eraseFirst({V} left,{V} right) {{ left.clear(); }}
void invoke({V} left,{V} right,{F} action) {{ action(left,right); }}
"""
FORWARD = f"""import readings
import actions
void relay({V} a,{V} b,{F} cb) {{ invoke(a,b,cb); }}
void reverseOrder({V} left,{V} right) {{ clearInOrder(right,left); }}
void secondThenFirst({V} left,{V} right,{RIGHT} cb) {{
    rightVisit(left,right,cb); left.clear();
}}
void forwardEarly({V} left,{V} right) {{ earlyOrErase(right,left); }}
void reverseErase({V} a,{V} b) {{ eraseRight(b,a); }}
void twiceErase({V} a,{V} b) {{ eraseBoth(b,b); }}
void discardThenStop({V} a,{V} b) {{ eraseThenStop(a,b); }}
void markRight({V} left,{V} right,{RIGHT} cb) {{ rightVisit(left,right,cb); }}
void flipRight({V} left,{V} right,{RIGHT} cb) {{ rightVisit(right,left,cb); }}
void allowObserver({V} a,{V} b,{OBSERVER} cb) {{ relay(a,b,cb); }}
void useMark({V} a,{V} b) {{ relay(a,b,mark); }}
"""
PROGRAM = """module-semantics: MODE-by-default
import readings
import actions
import forwarding
int32 measured(view<Reading> row) { return row.value; }
int32 decode() {
    Vector<Reading> primary=new Vector<Reading>(); primary.push(new Reading());
    Vector<Reading> other=new Vector<Reading>(); other.push(new Reading());
    primary[0].value=41; other[0].value=5;
    BIND_A BIND_B
    if(measured(a)+measured(b)!=46){return 90;}
    BODY
}
int32 main(){return decode()-EXPECTED;}
"""
CASES = {
    "unary": ("visitOne(primary,markOne); return a.value+a.seen*10+b.seen;", 111),
    "separate": ("relay(primary,other,mark); return a.value+a.seen*10+b.seen;", 48),
    "same": ("relay(primary,primary,mark); return a.value+a.seen*10+b.seen;", 111),
    "throw": ("""try { relay(other,primary,stop); return 99; }
    catch (VisitError.Stopped e) { return a.value+a.seen*10+b.seen; }""", 111),
    "bounds-throw": ("""try { relay(other,primary,outOfRange); return 99; }
    catch (Exception e) { return a.value+a.seen*10+b.seen; }""", 41),
    "readonly-to-writable": ("allowObserver(primary,other,observePair); return a.value+a.seen*10+b.seen;", 41),
    "observer-rejects-write": ("readOnly(primary,other,mark); return a.value;", "callback must preserve"),
    "observer-rejects-forwarded-write": ("readOnly(primary,other,useMark); return a.value;", "callback must preserve"),
    "fixed-target-forward": ("relay(primary,other,useMark); return a.value+a.seen*10+b.seen;", 48),
    "selected-yes": ("relay(primary,other,chooseMark); return a.value+a.seen*10+b.seen;", 48),
    "selected-no": ("relay(other,primary,chooseMark); return a.value+a.seen*10+b.seen;", 48),
    "conditional-throw": ("""try { relay(other,primary,chooseStop); return 99; }
    catch (VisitError.Stopped e) { return a.value+a.seen*10+b.seen; }""", 111),
    "conditional-clear": ("conditionalErase(primary,other); return a.value+cast<int32>(other.size());", 41),
    "marked-spare": ("markRight(primary,other,eraseRight); return a.value+cast<int32>(other.size());", 41),
    "marked-swapped": ("flipRight(other,primary,eraseRight); return a.value+cast<int32>(other.size());", 41),
    "marked-named-alias": ("ALIAS=other; markRight(primary,also,eraseRight); return a.value+cast<int32>(other.size());", 41),
    "marked-both": ("bothVisit(primary,other,eraseBoth); return cast<int32>(primary.size()+other.size());", 0),
    "marked-both-same": ("bothVisit(other,other,eraseBoth); return a.value+cast<int32>(other.size());", 41),
    "marked-throw": ("""try { markRight(primary,other,eraseThenStop); return 99; }
    catch (VisitError.Stopped e) { return a.value+cast<int32>(other.size()); }""", 41),
    "early-direct": ("""try { earlyOrErase(primary,primary); return 99; }
    catch (VisitError.Stopped e) { return a.value; }""", 41),
    "early-forwarded": ("""try { forwardEarly(primary,other); return 99; }
    catch (VisitError.Stopped e) { return a.value; }""", 41),
    "early-marked-unknown": ("""try { markRight(primary,primary,earlyOrErase); return 99; }
    catch (VisitError.Stopped e) { return a.value; }""", "CLY2101"),
    "between-clears": ("""try { clearInOrder(primary,other); return 99; }
    catch (VisitError.Stopped e) { return b.value+cast<int32>(primary.size()); }""", 5),
    "between-reversed": ("""try { reverseOrder(other,primary); return 99; }
    catch (VisitError.Stopped e) { return b.value+cast<int32>(primary.size()); }""", 5),
    "between-first-stale": ("""try { clearInOrder(primary,other); return 99; }
    catch (VisitError.Stopped e) { return a.value; }""", "CLY2101"),
    "between-same-stale": ("""try { clearInOrder(primary,primary); return 99; }
    catch (VisitError.Stopped e) { return a.value; }""", "CLY2101"),
    "between-alias-stale": ("""ALIAS=primary; try { reverseOrder(also,primary); return 99; }
    catch (VisitError.Stopped e) { return a.value; }""", "CLY2101"),
    "either-left-stale": ("""a.value=5; try { clearEitherThenThrow(primary,other); return 99; }
    catch (VisitError.Stopped e) { return a.value; }""", "CLY2101"),
    "either-right-stale": ("""try { clearEitherThenThrow(primary,other); return 99; }
    catch (VisitError.Stopped e) { return b.value; }""", "CLY2101"),
    "unknown-between": ("""try { secondThenFirst(primary,other,eraseThenStop); return 99; }
    catch (VisitError.Stopped e) { return a.value+cast<int32>(other.size()); }""", 41),
    "unknown-between-same-stale": ("""try { secondThenFirst(primary,primary,eraseThenStop); return 99; }
    catch (VisitError.Stopped e) { return a.value; }""", "CLY2101"),
    "unknown-between-normal-stale": ("secondThenFirst(primary,other,eraseRight); return a.value;", "CLY2101"),
    "normal-clear-control": ("Vector<Reading> empty=new Vector<Reading>(); earlyOrErase(empty,primary); return cast<int32>(primary.size())+b.value;", 5),
    "normal-clear-stale": ("Vector<Reading> empty=new Vector<Reading>(); earlyOrErase(empty,primary); return a.value;", "CLY2101"),
    "mixed-throw-stale": ("""try { sameTypeTwice(other,primary); return 99; }
    catch (VisitError.Stopped e) { return a.value; }""", "CLY2101"),
    "split-early": ("""try { splitType(other,primary); return 99; }
    catch (VisitError.Stopped e) { return a.value; }
    catch (VisitError.Late e) { return cast<int32>(primary.size()); }""", 41),
    "split-late": ("""try { splitType(primary,primary); return 99; }
    catch (VisitError.Stopped e) { return a.value; }
    catch (VisitError.Late e) { return cast<int32>(primary.size()); }""", 0),
    "split-late-stale": ("""try { splitType(primary,primary); return 99; }
    catch (VisitError.Late e) { return a.value; }""", "CLY2101"),
    "restored-distinct": ("""try { stopOrClearBoth(primary,other); return 99; }
    catch (VisitError.Stopped e) { other.clear(); return a.value; }""", 41),
    "restored-other-survives": ("""try { stopOrClearBoth(primary,other); return 99; }
    catch (VisitError.Stopped e) { primary.clear(); return b.value; }""", 5),
    "restored-first-stale": ("""try { stopOrClearBoth(primary,other); return 99; }
    catch (VisitError.Stopped e) { primary.clear(); return a.value; }""", "CLY2101"),
    "restored-second-stale": ("""try { stopOrClearBoth(primary,other); return 99; }
    catch (VisitError.Stopped e) { other.clear(); return b.value; }""", "CLY2101"),
    "marked-wrong-slot": ("markRight(primary,other,eraseFirst); return a.value;", "callback may only clear"),
    "marked-same-stale": ("markRight(primary,primary,eraseRight); return a.value;", "CLY2101"),
    "marked-alias-stale": ("ALIAS=primary; markRight(primary,also,eraseRight); return a.value;", "CLY2101"),
    "marked-flipped-stale": ("flipRight(primary,other,eraseRight); return a.value;", "CLY2101"),
    "marked-alias-catch-stale": ("""ALIAS=primary; try { markRight(primary,also,eraseThenStop); return 99; }
    catch (VisitError.Stopped e) { return a.value; }""", "CLY2101"),
    "marked-catch-stale": ("""try { markRight(primary,primary,eraseThenStop); return 99; }
    catch (VisitError.Stopped e) { return a.value; }""", "CLY2101"),
    "conditional-stale": ("conditionalErase(primary,primary); return a.value;", "CLY2101"),
    "conditional-false-contract": ("relay(primary,primary,conditionalErase); return a.value;", "callback must preserve"),
    "different": ("reverseErase(other,primary); return a.value+cast<int32>(other.size());", 41),
    "repeat-formal": ("twiceErase(primary,other); return a.value+cast<int32>(other.size());", 41),
    "different-throw": ("""try { discardThenStop(primary,other); return 99; }
    catch (VisitError.Stopped e) { return a.value+cast<int32>(other.size()); }""", 41),
    "named-alias": ("ALIAS=other; reverseErase(also,primary); return a.value+cast<int32>(also.size());", 41),
    "named-alias-twice": ("ALIAS=other; eraseBoth(also,other); return a.value+cast<int32>(other.size());", 41),
    "named-alias-stale": ("ALIAS=primary; eraseRight(primary,also); return a.value;", "CLY2101"),
    "same-stale": ("reverseErase(primary,primary); return a.value;", "CLY2101"),
    "different-stale": ("reverseErase(other,primary); return b.value;", "CLY2101"),
    "repeat-stale": ("twiceErase(primary,other); return b.value;", "CLY2101"),
    "throw-stale": ("""try { discardThenStop(primary,primary); return 99; }
    catch (VisitError.Stopped e) { return a.value; }""", "CLY2101"),
    "false-contract": ("relay(primary,primary,eraseRight); return a.value;", "callback must preserve"),
    "unknown-arm": ("relay(primary,other,unknownArm); return a.value;", "callback must preserve"),
    "unknown-effect": ("relay(primary,other,unproved); return a.value;", "callback must preserve"),
}


def qualify(sdk, work):
    sdk, work = Path(sdk).resolve(), Path(work).resolve()
    work.mkdir(parents=True, exist_ok=True)
    compiler = sdk / "bin/clythc"
    env = dict(os.environ, TMPDIR=str(work), CLYTH_ZIG_TARGET=os.uname().machine+"-linux-musl")
    env.setdefault("ZIG_GLOBAL_CACHE_DIR", str(work/"zig-global"))
    env.setdefault("ZIG_LOCAL_CACHE_DIR", str(work/"zig-local"))

    def run(*args, reject=None):
        result = subprocess.run(args, cwd=work, env=env, capture_output=True, text=True)
        if reject is None and result.returncode:
            raise RuntimeError(f"{args}\n{result.returncode}\n{result.stdout}{result.stderr}")
        if reject and (not result.returncode or reject not in result.stderr+result.stdout):
            raise AssertionError(f"expected {reject} from {args}\n{result.stdout}{result.stderr}")
        return result

    def module(name, code, args, stem=None, reject=None):
        path = work / ((stem or name)+".clyth")
        path.write_text(code)
        archive = path.with_suffix(".cmod")
        result = run(compiler, "build-module", path, "--name", name, *args, "-o", archive, reject=reject)
        if reject:
            path.with_suffix(".log").write_text(result.stderr+result.stdout)
        return archive

    bindings, objects = [], []
    for name, code in (("readings", TYPES), ("actions", ACTIONS), ("forwarding", FORWARD)):
        archive = module(name, code, bindings)
        bindings.extend(["--module", f"{name}={archive}"])
        obj = work / (name+"-audit.o")
        obj.write_bytes(subprocess.check_output(["ar", "p", archive, "unit.o"]))
        run("objcopy", "--redefine-sym", "free=frame_audit_free", obj)
        objects.append(obj)

    # Compare the actual dispatch instruction with a hand-written synchronous
    # call using the same two data pointers and native success result.
    c_file = work / "dispatch-control.c"
    c_file.write_text("_Bool dispatch(void *a, void *b, _Bool (*call)(void*,void*)) { return call(a,b); }\n")
    control = c_file.with_suffix(".o")
    run(sdk / "libexec/zig-c.sh", "-O2", "-fomit-frame-pointer", "-ffunction-sections", "-c", c_file, "-o", control)
    dispatch_text = native_text(objects[1], ".text.k.status.actions.invoke")
    control_text = native_text(control, ".text.dispatch")
    assert dispatch_text == native_text(objects[1], ".text.k.status.actions.rightVisit")
    assert dispatch_text == native_text(objects[1], ".text.k.status.actions.bothVisit")
    assert dispatch_text == control_text, (dispatch_text.hex(), control_text.hex())
    assembly = {}
    for obj, section in ((objects[1], ".text.k.status.actions.invoke"),
                         (objects[2], ".text.k.status.forwarding.relay"), (control, ".text.dispatch")):
        asm = run("objdump", "-drw", "-j", section, obj).stdout
        (work / (section[6:]+".asm")).write_text(asm)
        assembly[section] = native_text(obj, section).hex()
    results = {}
    native = {}
    for style, mode, lhs, rhs in (("implicit", "share", "Reading", ""),
                                  ("short", "copy", "Reading", "view "),
                                  ("full", "copy", "view<Reading>", "")):
        template = PROGRAM.replace("MODE", mode)
        for label, name, owner in (("A", "a", "primary"), ("B", "b", "other")):
            template = template.replace("BIND_"+label, f"{lhs} {name}={rhs}{owner}[0];")
        for name, (body, expected) in CASES.items():
            body = body.replace("ALIAS=", f"{lhs.replace('Reading', 'Vector<Reading>')} also={rhs}")
            reject = expected if isinstance(expected, str) else None
            src = work / f"{name}-{style}.clyth"
            src.write_text(template.replace("BODY", body).replace("EXPECTED", str(expected if not reject else 0)))
            exe, ir = src.with_suffix(""), src.with_suffix(".ll")
            result = run(compiler, "build", src, *bindings, "--emit-llvm", ir, "-o", exe, reject=reject)
            if reject:
                message = result.stderr+result.stdout
                src.with_suffix(".log").write_text(message)
                if reject == "CLY2101":
                    binding = "b" if name in ("different-stale", "repeat-stale", "restored-second-stale", "either-right-stale") else "a"
                    assert f"'{binding}'" in message and "Backing lifetime ended here" in message, message
                else:
                    target = {
                        "false-contract": "eraseRight",
                        "conditional-false-contract": "conditionalErase",
                        "unknown-effect": "unproved",
                        "unknown-arm": "unknownArm",
                        "observer-rejects-write": "mark",
                        "observer-rejects-forwarded-write": "useMark",
                        "marked-wrong-slot": "eraseFirst",
                    }[name]
                    assert re.search(rf"(?:relay|readOnly|markRight)\([^\n]+,{target}\);[^\n]*\n[^\n]*\^{{{len(target)}}}", message), message
            else:
                run(exe)
                audit = work / f"{name}-{style}.audit"
                build_audit(run, sdk, ir, objects, 1, audit)
                run(audit)
                text = native_text(exe)
                if name in native:
                    assert native[name] == text, name
                native[name] = text
            results[f"{style}/{name}"] = expected

    for style, mode, binding in (("implicit","share","Reading first=a[0];"),
                                 ("short","copy","Reading first=view a[0];"),
                                 ("full","copy","view<Reading> first=a[0];")):
        for alias in (False,True):
            source = work/f"inside-dispatch-{style}-{int(alias)}.clyth"
            rhs = "a" if alias else "b"
            source.write_text(f"""module-semantics: {mode}-by-default
import readings
import actions
int32 hold({RIGHT} cb) {{
  Vector<Reading> a=new Vector<Reading>(); a.push(new Reading()); a[0].value=41;
  Vector<Reading> b=new Vector<Reading>(); b.push(new Reading());
  {binding} cb(a,{rhs}); return first.value;
}}
int32 main() {{ return hold(eraseRight)-41; }}
""")
            result=run(compiler,"build",source,*bindings[:4],"-o",source.with_suffix(""),
                       reject="CLY2101" if alias else None)
            if alias:
                assert "'first'" in result.stderr and "Backing lifetime ended here" in result.stderr
                source.with_suffix(".log").write_text(result.stderr)
            else:
                run(source.with_suffix(""))
    # A complementary condition cannot restore an element lost at an intervening
    # indirect call. Give the function its own vector so its origin is exact.
    for style, mode, bind in (("implicit","share","Reading old=rows[0];"),
                              ("short","copy","Reading old=view rows[0];"),
                              ("full","copy","view<Reading> old=rows[0];")):
        guard=work/f"marked-guard-{style}.clyth"
        guard.write_text(f"""module-semantics: {mode}-by-default
import readings
import actions
int32 guarded(bool flag,void(may_clear {V}) call) {{
  Vector<Reading> rows=new Vector<Reading>(); rows.push(new Reading()); {bind}
  Reading current=new Reading(); view<Reading> prior=current;
  if (flag) {{ current=new Reading(); }}
  call(rows);
  if (!flag) {{ return old.value; }}
  return 0;
}}
int32 main() {{return guarded(false,clearOne);}}
""")
        result=run(compiler,"build",guard,*bindings[:4],"-o",guard.with_suffix(""),reject="CLY2101")
        assert "'old'" in result.stderr and "Backing lifetime ended here" in result.stderr
        guard.with_suffix(".log").write_text(result.stderr)
    module("overpromise", f"import readings\nimport actions\nvoid bad({V} a,{V} b,{RIGHT} cb) {{ invoke(a,b,cb); }}\n",
           bindings[:4], reject="callback contract mismatch")
    module("conflict", f"import readings\nvoid bad({RIGHT} preserves_backing cb) {{}}\n",
           bindings[:2], reject="cannot promise to preserve all backing")
    module("upgrade", f"import readings\nimport actions\nvoid bad({V} a,{V} b,{F} cb) {{ readOnly(a,b,cb); }}\n",
           bindings[:4], reject="callback contract mismatch")
    module("unchecked", "extern C void opaque(int32* ptr);\n", [], reject="trusted declaration outside")
    module("stored", f"import readings\nstruct Saved {{ {F} later; }}\n", bindings[:2], reject="callback")
    module("deferred", f"import readings\nclythroutine runLater({F} cb) -> int32 {{ return 0; }}\n",
           bindings[:2], reject="cannot cross a thread boundary")

    # Keep the interface and checked call sites unchanged. Changing only mark's
    # body breaks its export as a preserving target and invalidates old clients.
    changed = module("actions", ACTIONS.replace("right[0].seen=7;", "right.clear();", 1),
                     bindings[:2], "changed-actions")
    rebound = bindings[:2] + ["--module", f"actions={changed}"]
    src = work / "same-full.clyth"
    stale = run(compiler, "build", src, *rebound, *bindings[4:], "-o", work/"stale-forward",
                reject="mismatched")
    (work/"stale-forward.log").write_text(stale.stderr+stale.stdout)
    module("forwarding", FORWARD, rebound, "rebuilt-forward", reject="callback must preserve")
    # A change to the callback contract itself must also invalidate transitively
    # built modules, even though both versions lower to the same native ABI.
    old_sig = f"void invoke({V} left,{V} right,{F} action)"
    new_sig = f"void invoke({V} left,{V} right,{OBSERVER} action)"
    assert ACTIONS.count(old_sig) == 1
    tightened = module("actions", ACTIONS.replace(old_sig,new_sig), bindings[:2], "readonly-actions")
    stricter = bindings[:2] + ["--module", f"actions={tightened}"]
    stale = run(compiler, "build", src, *stricter, *bindings[4:], "-o", work/"stale-contract",
                reject="mismatched")
    (work/"stale-contract.log").write_text(stale.stderr+stale.stdout)
    module("forwarding", FORWARD, stricter, "rebuilt-contract", reject="callback contract mismatch")
    data = {"cases": results, "native_text": {k: hashlib.sha256(v).hexdigest() for k,v in native.items()},
            "dispatch_comparison": assembly, "architecture": platform.machine(),
            "indirect_body_controls": 6, "intervening_clear_controls": 3,
            "separate_modules": 3, "stale_module_rejected": True, "changed_target_rejected": True,
            "changed_callback_contract_rejected": True}
    (work/"callback-contract-results.json").write_text(json.dumps(data, indent=2)+"\n")
    print(f"Callback contracts passed {len(results)} decisions with {len(native)*3} native cleanup audits.")


def qualify_frame_visitor(run, compiler, sdk, work, bindings, objects):
    """Read a real four-byte frame, edit its second sample, then use both outstanding views."""
    v = "view<Vector<Sample>>"
    visitor = f"void({v}) preserves_backing"
    modules = [
        ("samplevisit", f"""import samples
void writeSample({v} rows) {{ rows[1].value=7; }}
void dispatchVisit({v} rows,{visitor} cb) {{ cb(rows); }}
"""),
        ("sampleforward", f"""import samples
import samplevisit
void forwardVisit({v} rows,{visitor} cb) {{ dispatchVisit(rows,cb); }}
"""),
    ]
    args = list(bindings)
    audited_objects = list(objects)
    for name, code in modules:
        src = work / (name+".clyth")
        src.write_text(code)
        archive = src.with_suffix(".cmod")
        run(compiler, "build-module", src, "--name", name, *args, "-o", archive)
        args += ["--module", f"{name}={archive}"]
        obj = src.with_suffix(".o")
        obj.write_bytes(subprocess.check_output(["ar", "p", archive, "unit.o"]))
        run("objcopy", "--redefine-sym", "free=frame_audit_free", obj)
        audited_objects.append(obj)
    original = (Path(__file__).resolve().parent / "app/main.clyth").read_text()
    original = original.replace("import dispatch", "import dispatch\nimport samplevisit\nimport sampleforward")
    original = original.replace("    int32 total=", "    forwardVisit(rows,writeSample);\n    int32 total=")
    text_sections = []
    results = {}
    for style, mode, declaration, rhs in (
        ("implicit", "share", "Sample", ""), ("short", "copy", "Sample", "view "),
        ("full", "copy", "view<Sample>", "")
    ):
        src = work / ("frame-visitor-"+style+".clyth")
        source = original.replace("view<Sample> first=", declaration+" first="+rhs)
        source = source.replace("view<Sample> second=", declaration+" second="+rhs)
        if mode == "copy":
            source = source.replace("Calibration prior=current;", "view<Calibration> prior=current;")
        src.write_text("module-semantics: "+mode+"-by-default\n"+source)
        exe, ir = src.with_suffix(""), src.with_suffix(".ll")
        run(compiler, "build", src, *args, "--emit-llvm", ir, "-o", exe)
        audit = exe.with_suffix(".audit")
        build_audit(run, sdk, ir, audited_objects, 3, audit)
        samples = []
        for data in (bytes([1,1,2,0]), bytes([4,0,255,1])):
            (work / "frame.bin").write_bytes(data)
            first = int.from_bytes(data[:2], "little")
            total = first+7
            expected = f"{2*total+2} {total+2}\n"
            assert run(exe).stdout == run(audit).stdout == expected
            samples.append(expected.strip())
        text_sections.append(native_text(exe))
        results[style] = {"outputs":samples, "text_sha256":hashlib.sha256(text_sections[-1]).hexdigest()}
    assert len(set(text_sections)) == 1
    (work / "frame-callback-results.json").write_text(json.dumps(results,indent=2)+"\n")


if __name__ == "__main__":
    qualify(*sys.argv[1:])
