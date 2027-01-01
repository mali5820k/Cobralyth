# SPDX-FileCopyrightText: 2026 Muhammad H. Ali
# SPDX-License-Identifier: MIT
"""Observe the backing through each spelling. Compare lexical placement with a named owner."""
import re
import subprocess


def native_text(binary, section=".text"):
    data = subprocess.check_output(["objcopy", "-O", "binary", "--only-section=" + section, binary, "/dev/stdout"])
    assert data, (binary, section)
    return data


def qualify_borrows(run, compiler, sdk, work, bindings):
    module = work / "origins.cmod"
    helpers = work / "origins.clyth"
    helpers.write_text("""import samples
view<Sample> forwardFirst(view<Vector<Sample>> rows) { return firstSample(rows); }
int32 readRow(view<Sample> row) { return row.value; }
""")
    run(compiler, "build-module", helpers, "--name", "origins", *bindings[:2], "-o", module)
    args = [*bindings[:2], "--module", f"origins={module}"]
    template = """module-semantics: MODE-by-default
import samples
import origins
int32 main() {
    Vector<Sample> rows=new Vector<Sample>(); rows.push(new Sample()); rows.push(new Sample());
    rows[0].value=1; rows[1].value=2;
    BIND
    row.value=31;
    if (rows[0].value!=31 || readRow(row)!=31) { return 1; }
    view<Sample> neighbour=rows[1];
    rows[0]=new Sample();
    END
}
"""
    spellings = (("copy", "view<Sample> row="), ("copy", "Sample row=view "), ("share", "Sample row="))
    for origin in ("rows[0]", "forwardFirst(rows)"):
        passed = []
        for i, (mode, spelling) in enumerate(spellings):
            code = template.replace("MODE", mode).replace("BIND", spelling + origin + ";")
            for case, change, tail, diagnostic in (
                ("neighbour", "", "return rows[0].value+neighbour.value-2;", None),
                ("replaced", "", "return readRow(row);", "CLY2101"),
                ("cleared", "rows.clear();", "return readRow(row);", "CLY2101"),
                ("released", "rows=null;", "return readRow(row);", "CLY2101"),
            ):
                src = work / f"borrow-{i}-{'index' if origin.startswith('rows') else 'forward'}-{case}.clyth"
                src.write_text(code.replace("rows[0]=new Sample();", change or "rows[0]=new Sample();").replace("END", tail))
                program = src.with_suffix("")
                result = run(compiler, "build", src, *args, "-o", program, reject=diagnostic)
                if diagnostic:
                    assert "'row'" in result.stderr
                    src.with_suffix(".log").write_text(result.stderr)
                else:
                    run(program)
                    passed.append(native_text(program))
        assert len(passed) == 3 and len(set(passed)) == 1

    for i, (mode, spelling) in enumerate(spellings):
        code = f"""module-semantics: {mode}-by-default
import samples
clythroutine ownedParameter(Sample input) -> int32 {{
    {spelling}input; row.value=11; return input.value;
}}
int32 main() {{
    Vector<Sample> rows=new Vector<Sample>(); {spelling}rows.push(new Sample());
    row.value=7; if (rows[0].value!=7) {{ return 1; }}
    Routine<int32> job=run ownedParameter(new Sample()); return job.join()-11;
}}
"""
        src = work / f"owner-formal-{i}.clyth"
        src.write_text(code)
        run(compiler, "build", src, *bindings[:2], "-o", src.with_suffix(""))
        run(src.with_suffix(""))

    # An exported function remains inspectable after optimization. Its caller
    # only supplies the input and checks the result. Compare compiler-produced
    # machine code in the actual relocatable unit as well as its linked output.
    case = """struct Point { int32 x; int32 y; }
int32 checksum(int32 seed) {
    BIND view<Point> b=a;
    b.x=seed; a.y=b.x+3; return a.x+b.y;
}
"""
    consumer = work / "bounded-consumer.clyth"
    consumer.write_text("import points\nint32 main() { return checksum(8)-19; }\n")
    texts = []
    for name, binding in (("local", "Point owner=new Point(); view<Point> a=owner;"),
                          ("materialized", "Point a=view new Point();")):
        src = work / f"bounded-{name}.clyth"
        src.write_text(case.replace("BIND", binding))
        unit = src.with_suffix(".cmod")
        run(compiler, "build-module", src, "--name", "points", "-o", unit)
        obj = src.with_suffix(".o")
        obj.write_bytes(subprocess.check_output(["ar", "p", unit, "unit.o"]))
        asm = subprocess.check_output(["objdump", "-dr", obj], text=True)
        src.with_suffix(".asm").write_text(asm)
        body = re.search(r"<k\.result\.points\.checksum>:\n(.*?)(?:\n\n|\Z)", asm, re.S)
        assert body and "call" not in body[1] and "malloc" not in body[1]
        app = src.with_suffix("")
        run(compiler, "build", consumer, "--module", f"points={unit}", "-o", app)
        run(app)
        standalone = src.with_stem(src.stem + "-ir")
        standalone.write_text(src.read_text() + "\nint32 main() { return checksum(8)-19; }\n")
        ir = standalone.with_suffix(".ll")
        run(compiler, "emit-llvm", standalone, "-o", ir)
        function = re.search(r"^define [^\n]+ @k\.result\.checksum\([^\n]+\n(.*?)^}", ir.read_text(), re.M | re.S)
        assert function and function[1].count("alloca %T.Point") == 1
        calls = re.findall(r"\bcall [^@\n]+@([\w.]+)\(", function[1])
        assert all(name not in calls for name in ("malloc", "calloc", "free"))
        texts.append((native_text(obj, ".text.k.result.points.checksum"), native_text(app), calls))
    assert texts[0] == texts[1]
    # A constructor may fail before the implicit owner is published. Exercise
    # both exits and compare guard destruction order with the named equivalent.
    throwing = """exception Stop { Bad }
int32 attempts=0; int32 drops=0;
struct Guard { int32 id; void on_free() { drops=drops*10+this.id; } }
struct Point {
    int32 x;
    constructor(bool stop) { attempts=attempts+1; this.x=4; if (stop) { raise Stop.Bad("bad"); } }
}
int32 exercise(bool stop) {
    Guard outer=new Guard(); outer.id=1;
    try { Guard inner=new Guard(); inner.id=2;
        Point p=view new Point(stop); view<Point> other=p; other.x=7; return p.x;
    } catch (Stop.Bad e) { if (e.message=="bad" && drops==2) { return 11; } return 1; }
}
int32 main() {
    if (exercise(false)!=7 || drops!=21 || attempts!=1) { return 1; }
    drops=0;
    if (exercise(true)!=11 || drops!=21 || attempts!=2) { return 2; } return 0;
}
"""
    results = []
    for name, init in (("borrow", "Point p=view new Point(stop);"),
                       ("owner", "Point owner=new Point(stop); view<Point> p=owner;")):
        src = work / f"bounded-ctor-{name}.clyth"
        src.write_text(throwing.replace("Point p=view new Point(stop);", init))
        binary = src.with_suffix("")
        run(compiler, "build", src, "-o", binary)
        run(binary)
        results.append(native_text(binary))
    assert results[0] == results[1]
    for name, text, diagnostic in (
        ("released-owner", "int32 bad() { Point owner=new Point(); Point p=view owner; owner=null; return p.x; }", "CLY2101"),
        ("local-escape", "view<Point> bad() { Point a=view new Point(); return a; }", "CLY2103"),
        ("temp-argument", "view<Point> id(view<Point> p) { return p; }\nint32 runIt() { Point a=view id(new Point()); return a.x; }",
         "construction requires owner"),
        ("destructor", "struct Guard { int32 n; void on_free() { this.n=0; } }\nint32 runIt() { Guard g=view new Guard(); return g.n; }",
         "construction requires owner"),
    ):
        src = work / f"bounded-{name}.clyth"
        src.write_text("struct Point { int32 x; }\n" + text + "\nint32 main() { return 0; }")
        result = run(compiler, "build", src, "-o", src.with_suffix(""), reject=diagnostic)
        src.with_suffix(".log").write_text(result.stderr)
    print("Three borrow spellings passed indexed/forwarded identity and invalidation checks. Bounded and named owners emitted identical code.")
