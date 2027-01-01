# SPDX-FileCopyrightText: 2026 Muhammad H. Ali
# SPDX-License-Identifier: MIT
"""Compare the three borrow spellings at a native routine launch and join."""
from pathlib import Path
import hashlib
from borrow_probes import native_text

ROOT = Path(__file__).resolve().parents[4]
ORIGINAL = ROOT / "tests/conformance/routine-loan-record.clyth"
CASES = [
    ("lend-owner", "first", "delta=delta+1;", "alias.n+delta-42", None),
    ("lend-alias", "alias", "delta=delta+1;", "first.n+delta-42", None),
    ("read-other", "alias", "delta=other.n;", "first.n+delta-42", None),
    ("overlap-owner", "alias", "delta=first.n;", "0", "CLY2201"),
    ("overlap-alias", "first", "delta=alias.n;", "0", "CLY2201"),
    ("write-lender", "alias", "first.n=88;", "0", "CLY2201"),
]


def qualify_routines(run, compiler, work, styles):
    work.mkdir(exist_ok=True)
    results = {}
    native = {}
    for style, mode, _, prefix in styles:
        def binding(kind, name, owner):
            declared = f"view<{kind}>" if style == "full" else kind
            return f"{declared} {name}={prefix}{owner};"

        def check(label, source, error=None):
            path = work / f"{label}-{style}.clyth"
            path.write_text(f"module-semantics: {mode}-by-default\n" + source)
            app = path.with_suffix("")
            output = run(compiler, "build", path, "-o", app, reject=error)
            if error:
                path.with_suffix(".log").write_text(output.stderr)
            else:
                run(app)
                code = hashlib.sha256(native_text(app)).hexdigest()
                assert native.setdefault(label, code) == code
            results[f"{label}/{style}"] = error or 0

        for label, argument, parent, outcome, error in CASES:
            source = ORIGINAL.read_text().replace("int32 delta=0;", "int32 delta=0; Counter other=new Counter();other.n=1;"
                                                  + binding("Counter", "alias", "first"))
            source = source.replace("run advance(first)", f"run advance({argument})")
            check(label, source.replace("delta=delta+1;", parent).replace("first.n+delta-42", outcome), error)

        template = """clythroutine visit(PARAMS) -> int32 {return borrowed[0]+owned[0];}
int32 main(){Vector<int32> first=[21];Vector<int32> other=[21];BIND
    Routine<int32> task=run visit(ARGS);return task.join()-42;}"""
        for reversed_order in (False, True):
            params = ["view<Vector<int32>> borrowed", "Vector<int32> owned"]
            if reversed_order:
                params.reverse()
            for same in (False, True):
                arguments = ["alias", ("first" if same else "other") + ".transfer()"]
                if reversed_order:
                    arguments.reverse()
                program = template.replace("PARAMS", ",".join(params)).replace("ARGS", ",".join(arguments))
                reason = None
                if same:
                    reason = "live named local owner" if reversed_order else "owner changed during argument evaluation"
                check(f"transfer-{int(reversed_order)}-{int(same)}",
                      program.replace("BIND", binding("Vector<int32>", "alias", "first")), reason)

        two = """struct Counter{int32 n;}
clythroutine step(view<Counter> a,view<Counter> b)->void{a.n=19;b.n=22;}
int32 main(){Counter first=new Counter();Counter second=new Counter();Counter extra=new Counter();extra.n=1;
    A B int32 value=0;Routine<void> task=run step(left,right);value=FIELD.n;task.join();
    return first.n+second.n+value-42;}"""
        two = two.replace("A B", binding("Counter","left","first") + binding("Counter","right","second"))
        for field in ("extra", "first", "second"):
            check("two-"+field, two.replace("FIELD", field), None if field=="extra" else "CLY2201")

        # An exact borrowed formal stays live through a synchronous reborrow.
        source = ORIGINAL.read_text().split("int32 main()")[0] + """
int32 start(view<Counter> supplied){BIND Routine<void> h=run advance(alias);h.join();return 0;}
int32 main(){Counter here=new Counter();return start(here);}"""
        check("external-lender", source.replace("BIND",binding("Counter","alias","supplied")))
    assert native["lend-owner"] == native["lend-alias"]
    return {"cases": results, "native_text": native}
