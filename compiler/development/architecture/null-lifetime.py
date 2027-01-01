#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 Muhammad H. Ali
# SPDX-License-Identifier: MIT
"""Check lexical cleanup for shared names using independent values and drop order."""
from hashlib import sha256
from pathlib import Path
import subprocess
import sys

exe = Path(sys.argv[1]).resolve()
work = Path(sys.argv[2]).resolve()
work.mkdir(parents=True, exist_ok=True)
results = []
meter = """int32 drops=0;
struct Meter {
    int32 count;
    void on_free() { drops=drops*10+this.count; }
}
"""


def check(label, body, error=None, mode="share", prelude=meter, expected_output=None):
    source = work / (label + ".clyth")
    source.write_text(f"module-semantics: {mode}-by-default\n" + prelude + body + "\n")
    app = source.with_suffix("")
    proc = subprocess.run([exe, "build", source, "-o", app, "--emit-llvm", source.with_suffix(".ll")],
                          text=True, capture_output=True)
    source.with_suffix(".log").write_text(proc.stdout + proc.stderr)
    if error:
        assert proc.returncode and error in proc.stderr, (label, error, proc.stderr)
    else:
        assert proc.returncode == 0, (label, proc.stderr)
        status = subprocess.run([app], timeout=10, stdout=subprocess.PIPE)
        assert status.returncode == 0, (label, status.returncode)
        if expected_output is not None:
            assert status.stdout == expected_output, label
    results.append((label, error or "ran"))
    print(*results[-1], flush=True)
    return app


chain = """int32 exercise() {
    Meter first=new Meter(); first.count=1;
    ACTIVE
    SAVED
    first=null;
    if (drops!=0) { return 1; }
    saved.count=7;
    if (active.count!=7) { return 2; }
    active=null;
    return saved.count-7;
}
int32 main() { if (exercise()!=0 || drops!=7) { return 3; } return 0; }
"""
def text_hash(app):
    code = subprocess.check_output(["objcopy", "--only-section=.text", "-O", "binary", app, "/dev/stdout"])
    assert code
    return sha256(code).hexdigest()


# Independent control for the cost of both aliases and both name clears.
owner_only = """int32 exercise() {
    Meter first=new Meter(); first.count=1;
    if (drops!=0) { return 1; }
    first.count=7;
    if (first.count!=7) { return 2; }
    return first.count-7;
}
int32 main() { if (exercise()!=0 || drops!=7) { return 3; } return 0; }
"""
codes = {"owner": text_hash(check("owner", owner_only))}
for style, a, b in (("implicit", "Meter active=first;", "Meter saved=active;"),
                    ("short", "Meter active=view first;", "Meter saved=view active;"),
                    ("full", "view<Meter> active=first;", "view<Meter> saved=active;")):
    program = chain.replace("ACTIVE", a).replace("SAVED", b)
    if style != "implicit":
        check("copy-" + style, program, "CLY2101", mode="copy")
    for name, edit in ((style, program), (style + "-control", program.replace("first=null;", ""))):
        codes[name] = text_hash(check(name, edit))
    replaced = program.replace("first=null;", "first=new Meter(); first.count=3;").replace("drops!=7", "drops!=37")
    check(style + "-replace", replaced)
    if style != "implicit":
        check("copy-" + style + "-replace", replaced, "CLY2101", mode="copy")
    check(style + "-cleared-name", program.replace("return saved.count-7;", "return first.count;"), "CLY2103")

assert len(set(codes.values())) == 1, codes
print("All seven .text sections match", codes["implicit"], flush=True)

# One arm drops the public name, but both paths use the same storage.
# The emitted code must be as small as writing through the owner directly.
one_site = """int32 exercise(bool path) {
    Meter first=new Meter();
    BIND
    if (path) { first.count=6; CLEAR } else { first.count=5; }
""" + "    emitByte(88);\n" * 200 + """    if (drops!=0) { return 1; }
    return NAME.count;
}
int32 main() {
    if (exercise(false)!=5 || drops!=5) { return 2; }
    drops=0;
    if (exercise(true)!=6 || drops!=6) { return 3; }
    return 0;
}
"""
merged = {}
for name, binding in (("direct", ""), ("implicit", "Meter selected=first;"),
                      ("short", "Meter selected=view first;"), ("full", "view<Meter> selected=first;")):
    body = one_site.replace("BIND", binding).replace("CLEAR", "first=null;" if binding else "")
    app = check("same-site-" + name, body.replace("NAME", "selected" if binding else "first"),
                expected_output=b"X" * 400)
    assert app.with_suffix(".ll").read_text().count("call i32 @clyth_emitByte(") == 200
    merged[name] = (app.stat().st_size, text_hash(app))
assert len(set(merged.values())) == 1, merged
print("Direct and three conditional borrows match", merged["direct"], flush=True)

check("reinitialize", """int32 main() {
    Meter first=new Meter(); first.count=5;
    Meter active=first; Meter saved=active;
    first=null; active=null;
    if (drops!=0) { return 1; }
    first=new Meter(); first.count=6;
    saved.count=7; saved=null;
    if (drops!=7 || first.count!=6) { return 2; }
    first=null; return drops-76;
}""")
check("two-detached-objects", """int32 main() {
    Meter first=new Meter(); first.count=1; Meter saved=first;
    first=null;
    first=new Meter(); first.count=2; Meter next=first;
    first=null;
    if (saved.count!=1 || next.count!=2 || drops!=0) { return 1; }
    saved=null;
    if (drops!=1 || next.count!=2) { return 2; }
    next=null; return drops-12;
}""")
check("alias-ended-first", """int32 main() {
    Meter owner=new Meter(); owner.count=4; Meter other=owner;
    other=null; if (drops!=0) { return 1; }
    owner=null; return drops-4;
}""")
check("last-rebind", """int32 main() {
    Meter left=new Meter(); left.count=2; Meter keep=left;
    Meter right=new Meter(); right.count=4; Meter peer=right;
    left=null; right=null;
    keep=peer;
    if (drops!=2 || keep.count!=4) { return 1; }
    peer=null; keep.count=8; keep=null; return drops-28;
}""")
check("transfer", """int32 main() {
    Meter first=new Meter(); first.count=2;
    Meter saved=first; Meter next=first.transfer(); next=null;
    if (drops!=0 || saved.count!=2) { return 1; }
    saved.count=4; saved=null; return drops-4;
}""")
check("exits", """exception Stop;
int32 exercise(int32 mode) {
    int32 entering=drops;
    Meter first=new Meter(); first.count=4;
    Meter saved=first;
    Meter last=new Meter(); last.count=2;
    first=null;
    if (drops!=entering) { return 1; }
    saved.count=5;
    if (mode==1) { return saved.count-5; }
    if (mode==2) { raise Stop("exit"); }
    return 0;
}
int32 main() {
    if (exercise(0)!=0 || drops!=25) { return 1; }
    if (exercise(1)!=0 || drops!=2525) { return 2; }
    try { return exercise(2)+3; }
    catch (Stop e) { if (drops==252525) { return 0; } }
    return 4;
}""")
check("fallthrough", """void work() {
    Meter first=new Meter(); Meter saved=first;
    first=null; saved.count=3;
}
int32 main() { work(); return drops-3; }""")
check("unrelated", """int32 main() {
    Meter a=new Meter(); a.count=2;
    Meter b=new Meter(); b.count=7;
    Meter kept=b;
    a=null; if (drops!=2) { return 1; }
    b=null; if (drops!=2 || kept.count!=7) { return 2; }
    kept=null; return drops-27;
}""")
check("failed-reinitialization", """exception Fail;
struct Box {
    int32 n;
    constructor(int32 value) { if (value<0) { raise Fail("cancel"); } this.n=value; }
    void on_free() { drops=drops*10+this.n; }
}
int32 work() {
    Box first=new Box(2); Box saved=first;
    first=null; saved.n=3;
    first=new Box(-1);
    return 1;
}
int32 main() {
    try { return work(); }
    catch (Fail e) { return drops-3; }
}""", prelude="int32 drops=0;\n")
check("handler", """exception Fail;
int32 work() {
    Meter first=new Meter(); Meter saved=first;
    first=null;
    try { raise Fail("stop"); }
    catch (Fail e) { saved.count=5; return saved.count-5; }
}
int32 main() { if (work()!=0) { return 1; } return drops-5; }""")
check("iterations", """int32 main() {
    int32 i=0;
    while (i<3) {
        Meter a=new Meter(); Meter b=a; a=null;
        i=i+1; b.count=i;
        if (i==1) { continue; }
        if (i==3) { break; }
    }
    return drops-123;
}""")
check("conditional", """int32 exercise(bool flag) {
    Meter first=new Meter(); first.count=2; Meter saved=first;
    if (flag) { first=null; }
    saved.count=6;
    return saved.count-6;
}
int32 main() {
    if (exercise(true)!=0 || drops!=6) { return 1; }
    if (exercise(false)!=0 || drops!=66) { return 2; }
    return 0;
}""")
check("joined", """int32 exercise(bool flag) {
    Meter first=new Meter(); first.count=1;
    if (flag) { first=new Meter(); }
    Meter saved=first; first=null; saved.count=3; saved=null;
    return 0;
}
int32 main() {
    if (exercise(true)!=0 || drops!=13) { return 1; }
    if (exercise(false)!=0 || drops!=133) { return 2; }
    return 0;
}""")
check("escape", """view<Meter> escape() {
    Meter first=new Meter(); Meter saved=first; first=null; return saved;
}
int32 main() { return 0; }""", "returned view outlives local backing")
rows = """int32 main() {
    Vector<Meter> meters=new Vector<Meter>(); meters.push(new Meter());
    Vector<Meter> same=meters;
    Meter row=same[0]; row.count=3; meters=null;
    if (row.count!=3 || drops!=0) { return 1; }
    same=null; return drops-3;
}"""
check("nested", rows)
check("element-alone", """int32 main() {
    Vector<Meter> rows=new Vector<Meter>(); rows.push(new Meter());
    Meter element=rows[0]; rows=null; return element.count;
}""", "CLY2101")
check("last-name-ended", rows.replace("return drops-3;", "return row.count;"), "CLY2101")
check("clear", rows.replace("same=null; return drops-3;", "same.clear(); return row.count;"), "CLY2101")
check("independent", """int32 main() {
    Vector<int32> first=[7]; Vector<int32> other=first;
    other[0]=8; if (first[0]!=7) { return 1; }
    first=null; return other[0]-8;
}""", mode="copy")
print(len(results), "shared lifetime checks passed")
