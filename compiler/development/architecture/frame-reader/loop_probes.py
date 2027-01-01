# SPDX-FileCopyrightText: 2026 Muhammad H. Ali
# SPDX-License-Identifier: MIT
"""Check the pointer carried by a loop against its reaching backing on each edge."""
import hashlib
import json
import subprocess


def qualify_loops(run, compiler, work, modules, frame):
    owner_source = """struct Row { int32 value; }
int32 choose(bool left,int32 count) {
    Row a=new Row(); a.value=2; Row b=new Row(); b.value=7;
    BIND int32 i=0; int32 sum=0;
    while(TEST) { BODY }
    return sum+selected.value;
}
int32 main() { CHECK return 0; }
"""
    select = "if(left){selected=a; b=new Row(); b.value=7;} else{selected=b; a=new Row(); a.value=2;}"
    ends = "i=i+1; if(i==2){continue;} if(i==4){break;}"
    read = "sum=sum+selected.value;"
    # The read precedes the selection. With a changing predicate it must see
    # the pointer chosen on the previous trip, including after continue.
    alternating = select + "left=!left;"
    broken = select.replace("selected=b; a=new Row(); a.value=2;", "selected=b; b=new Row(); b.value=7;")
    cases = [
        ("unchanged-flag", read + select + ends, "i<count", [[False, 0, 2], [False, 1, 9], [False, 2, 16], [False, 9, 30], [True, 9, 10]]),
        ("changing-flag", read + alternating + ends, "i<count", [[True, 0, 2], [True, 1, 4], [False, 1, 9], [True, 9, 20], [False, 9, 20]]),
        ("long-run", read + alternating + "i=i+1; if(left){continue;}", "i<count", [[True, 10001, 45004], [False, 10001, 45009]]),
        ("visible-write", read + "if(left){selected=a;} else{selected=b;} selected.value=selected.value+1; "
         "if(left){if(a.value!=selected.value){return 91;}} else{if(b.value!=selected.value){return 92;}} left=!left;" + ends,
         "i<count", [[True, 0, 2], [True, 1, 5], [False, 1, 10], [True, 2, 13], [False, 2, 13]]),
        ("next-read-stale", read + broken + ends, "i<count", None),
        ("after-break-stale", broken + "break;", "i<count", None),
        ("after-continue-stale", read + broken + "i=i+1; continue;", "i<count", None),
        ("rebound-before-read", broken.replace("else{selected=b; b=new Row(); b.value=7;}", "else{selected=b; b=new Row(); b.value=7; selected=b;}") + read + ends, "i<count", [[False, 0, 2], [False, 2, 21], [True, 9, 10]]),
        ("zero-trip", broken + "break;", "false", [[False, 8, 2], [True, 0, 2]]),
        ("break-before-rebind", "if(left){break;} selected=b; a=new Row(); a.value=2;" + ends, "i<count", [[True, 8, 2], [False, 8, 7]]),
        ("separate-guard", "if(left){selected=a;} else{selected=b;} if(left){b=new Row(); b.value=7;} else{a=new Row(); a.value=2;}" + read + ends, "i<count", [[True, 3, 8], [False, 3, 28]]),
        ("changed-guard-stale", "if(left){selected=a;} else{selected=b;} left=!left; if(left){b=new Row(); b.value=7;} else{a=new Row(); a.value=2;}" + read + ends, "i<count", None),
        # The first trip invalidates a; only continue leads to the next read.
        ("stale-only-on-backedge", "if(i==0){selected=a; a=new Row(); i=i+1; continue;}" + read + "selected=b; break;", "i<count", None),
        ("rebind-after-backedge", "if(i==0){selected=a; a=new Row(); i=i+1; continue;} selected=b;" + read + "break;", "true", [[False, 1, 14]]),
    ]
    recovered = """try { Guard temporary=new Guard(); relayPhase(rows,true); return 9; }
    catch (Phase.Early e) { SECOND Sample spare=new Sample(); spare.value=7; int32 i=0;
        while(i<1){if(early){second=spare;} i=i+1;} return second.value; }
    catch (Phase.Late e) { return 0; }"""
    output = {}
    for style, mode in (("implicit", "share"), ("short", "copy"), ("full", "copy")):
        def binding(kind, name, source):
            if style == "full":
                return f"view<{kind}> {name}={source};"
            prefix = "view " if style == "short" else ""
            return f"{kind} {name}={prefix}{source};"

        def check(label, source, accepted, deps=()):
            p = work / f"iter-{label}-{style}.clyth"
            p.write_text(f"module-semantics: {mode}-by-default\n" + source)
            program, ir = p.with_suffix(""), p.with_suffix(".ll")
            r = run(compiler, "build", p, *deps, "--emit-llvm", ir, "-o", program,
                    reject=None if accepted else "CLY2101")
            if not accepted:
                assert "'selected'" in r.stderr and "Backing lifetime ended here." in r.stderr, r.stderr
                p.with_suffix(".log").write_text(r.stderr)
                return
            run(program)
            code = subprocess.check_output(["objcopy", "-O", "binary", "--only-section=.text", program, "/dev/stdout"])
            digest = hashlib.sha256(code).hexdigest()
            assert output.setdefault(label, digest) == digest, (label, style)

        for label, body, condition, expected in cases:
            checks = " ".join(f"if(choose({str(flag).lower()},{count})!={value}){{return 1;}}"
                              for flag, count, value in expected or [(False, 2, 0)])
            source = owner_source.replace("BIND", binding("Row", "selected", "a")).replace(
                "TEST", condition).replace("BODY", body).replace("CHECK", checks)
            check(label, source, expected is not None)
        source = frame.replace("GUARD_ALIAS", binding("Guard", "alias", "owner")).replace(
            "SAMPLE_ALIAS", binding("Sample", "first", "element")).replace("TRY", recovered.replace(
                "SECOND", binding("Sample", "second", "first"))).replace("EXPECTED_A", "7").replace("EXPECTED_B", "41")
        check("saved-handler", source, True, modules)

    (work / "loop-results.json").write_text(json.dumps(output, indent=2) + "\n")
    print("Loop-selected borrows passed in three spellings, including owner replacement, continue, break and the saved handler.")
