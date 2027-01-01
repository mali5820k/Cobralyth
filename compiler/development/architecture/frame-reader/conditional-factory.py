#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 Muhammad H. Ali
# SPDX-License-Identifier: MIT
"""Qualify a runtime-selected descriptor from a factory with arguments."""
import argparse
import hashlib
import json
import re
import shutil
from pathlib import Path
import subprocess

LIB = """exception Signal { Bad }
struct Descriptor { int32 tag; }
Descriptor load(int32 n) {
    Descriptor x=new Descriptor();
    x.tag=n;
    return x.transfer();
}
Descriptor checked(int32 n,bool fail) {
    Descriptor x=new Descriptor();
    x.tag=n;
    if(fail){raise Signal.Bad("stop");}
    return x.transfer();
}
int32 touch(view<Descriptor> d) { d.tag=d.tag+1; return d.tag; }
"""

BODY = """int32 run(bool yes,bool fail) {
    Descriptor value = new Descriptor();
    BEFORE
    if(yes){BODY}ELSE
    AFTER
}
int32 main(){
    if(run(true,false)!=17 || run(false,false)!=0){return 93;}
    THROW_TEST
    return 0;
}
"""

CASES = [
    ("literal", "", "value=load(17);", "", "return value.tag;", None),
    ("exception", "", "value=checked(17,fail);", "", "return value.tag;", None),
    ("fresh", "", "value=load(17);", "", "BIND now=PREFIXvalue;return now.tag;", None),
    ("stale", "BIND old=PREFIXvalue;", "value=load(17);", "", "return old.tag;", "CLY2101"),
    ("stale-checked", "BIND old=PREFIXvalue;", "value=checked(17,fail);", "", "return old.tag;", "CLY2101"),
    ("early", "BIND old=PREFIXvalue;", "value=load(17);return 17;", "", "return old.tag;", None),
    ("either", "", "value=load(17);", "else{value=load(0);}", "BIND now=PREFIXvalue;return now.tag;", None),
    ("local-argument", "", "int32 n=16;value=load(n);if(touch(value)!=17){return 91;}",
     "", "BIND now=PREFIXvalue;return now.tag;", None),
    ("second-write", "", "int32 n=17;value=load(n);value=null;", "", "return value.tag;", "conditional outer ownership"),
    ("prior-reference", "BIND old=PREFIXvalue;", "int32 n=16;value=load(n);if(touch(value)!=17){return 91;}",
     "", "return old.tag;", "CLY2101"),
    ("old-and-fresh", "BIND old=PREFIXvalue;", "int32 n=16;value=load(n);if(touch(value)!=17){return 91;}",
     "", "BIND now=PREFIXvalue;return now.tag;", None),
    ("prior-early", "BIND old=PREFIXvalue;", "int32 n=16;value=load(n);if(touch(value)!=17){return 91;}return 17;",
     "", "return old.tag;", None),
    ("twice", "", "int32 n=16;value=load(n);value=load(17);", "", "BIND now=PREFIXvalue;return now.tag;", None),
    ("second-throws", "", "int32 n=16;value=load(n);value=checked(17,fail);", "", "BIND now=PREFIXvalue;return now.tag;", None),
    ("literal-guard", "BIND old=PREFIXvalue;", "value=load(17);old=value;", "else{value=load(9);}", "return old.tag;", None),
    ("paired", "BIND old=PREFIXvalue;BIND peer=PREFIXvalue;", "value=load(16);old=value;peer=value;peer.tag=17;",
     "", "return old.tag;", None),
    ("split", "Descriptor other=load(1);BIND old=PREFIXvalue;BIND peer=PREFIXvalue;",
     "value=load(16);old=value;peer=other;", "", "return old.tag+peer.tag;", None),
    ("split-stale", "Descriptor other=load(1);BIND old=PREFIXvalue;BIND peer=PREFIXvalue;",
     "value=load(16);old=value;peer=other;", "", "other=load(2);return peer.tag;", "CLY2101"),
    ("split-live", "Descriptor other=load(1);BIND old=PREFIXvalue;BIND peer=PREFIXvalue;",
     "value=load(17);old=value;peer=other;", "", "other=load(2);return old.tag;", None),
    ("rebind", "BIND old=PREFIXvalue;", "value=load(17);old=value;", "", "return old.tag;", None),
    ("observe", "BIND old=PREFIXvalue;", "value=load(16);old=value;old.tag=17;", "", "return value.tag;", None),
    ("rebind-before", "Descriptor other=load(17);BIND old=PREFIXvalue;", "old=other;value=load(18);", "", "return old.tag;", None),
    ("both-arms", "BIND old=PREFIXvalue;", "value=load(16);old=value;", "else{value=load(0);old=value;}",
     "if(yes){old.tag=17;}return value.tag;", None),
    ("other-binding", "BIND old=PREFIXvalue;BIND also=PREFIXold;", "value=load(17);old=value;", "", "return also.tag;", "CLY2101"),
    ("second-expires", "BIND old=PREFIXvalue;", "value=load(16);old=value;value=load(17);", "", "return old.tag;", "CLY2101"),
    ("later-expires", "BIND old=PREFIXvalue;", "value=load(17);old=value;", "", "value=load(27);return old.tag;", "CLY2101"),
    ("other-expires", "Descriptor other=load(17);BIND old=PREFIXvalue;", "old=other;value=load(18);", "",
     "other=load(23);return old.tag;", "CLY2101"),
    ("other-lives", "Descriptor other=load(17);BIND old=PREFIXvalue;", "old=other;value=load(18);", "else{old=other;other.tag=0;}",
     "value=load(21);return old.tag;", None),
]

# A whole object can survive a replacement in share mode. Check the
# selected value independently on both arms. The two copy-mode controls
# still require CLY2101 on the exact same operation.
RETAINED = {"stale": 0, "stale-checked": 0, "prior-reference": 0, "other-binding": 0,
            "second-expires": 16, "later-expires": 17, "other-expires": 17, "split-stale": 1}

SPELLINGS = [("implicit", "share", "", "Descriptor"),
             ("short", "copy", "view ", "Descriptor"),
             ("full", "copy", "", "view<Descriptor>")]


def audit_result_slots(sdk, exe, raw):
    start = raw.index("define internal {i32,i1} @k.result.run(")
    end = raw.index("\n}", start)
    run = raw[start:end].replace("entry:\n", "entry:\n  %y = zext i1 %p0 to i32\n  %f = zext i1 %p1 to i32\n  call void @begin_case(i32 %y,i32 %f)\n")
    run, count = re.subn(r"^  (%\w+) = call ptr @malloc\(.*%T\.(?:descriptor\.)?Descriptor,.*$", r"\g<0>\n  call void @note_alloc(ptr \1)", run, flags=re.M)
    assert count == 3
    run = run.replace("  ret {i32,i1}", "  call void @end_case()\n  ret {i32,i1}")
    raw = raw[:start] + run + raw[end:]
    tag = "descriptor.Descriptor" if "%T.descriptor.Descriptor = type" in raw else "Descriptor"
    sig = "define internal void @drop."+tag+"(ptr %base) {"
    assert raw.count(sig)==1
    raw = raw.replace(sig, sig+"\n  call void @note_drop(ptr %base)").replace("@free(", "@observed_free(")
    start = raw.index("define internal {i32,i1} @k.result.main(")
    end = raw.index("\n}",start)
    raw = raw[:start] + raw[start:end].replace("  ret {i32,i1}", "  call void @check_cases()\n  ret {i32,i1}") + raw[end:]
    file = exe.with_suffix(".audit.ll")
    file.write_text(raw+"\ndeclare void @begin_case(i32,i32)\ndeclare void @note_alloc(ptr)\ndeclare void @note_drop(ptr)\ndeclare void @end_case()\ndeclare void @check_cases()\n")
    binary = exe.with_suffix(".audit")
    extra = []
    if tag != "Descriptor":
        obj = exe.with_suffix(".provider.o")
        obj.write_bytes(subprocess.check_output(["ar", "p", exe.parent/"descriptor.cmod", "unit.o"]))
        extra = [obj, "-DCOMPILED_PROVIDER"]
    subprocess.run([sdk/"libexec/zig-c.sh", *extra, "-Wno-override-module", file, sdk/"lib/platform.o", sdk/"lib/standard.o",
                    Path(__file__).with_name("conditional-factory-audit.c"), sdk/"lib/allocator.o",
                    "-Wl,--gc-sections", "-o", binary], check=True)
    subprocess.run([binary], check=True)


def qualify(sdk, work):
    work = work.resolve()
    work.mkdir(parents=True, exist_ok=True)
    compiler = sdk.resolve() / "bin/clythc"
    lib = work / "descriptor.clyth"
    lib.write_text("module-semantics: copy-by-default\n" + LIB)
    module = lib.with_suffix(".cmod")
    subprocess.run([compiler, "build-module", lib, "--name", "descriptor", "-o", module], check=True)
    lib.unlink()
    results = {}
    for provider, definitions, flags in [("local", LIB, []),
                                        ("imported", "import descriptor\n", ["--module", "descriptor="+str(module)])]:
        for name, before, body, alternate, after, diagnostic in CASES:
            styles = SPELLINGS
            # These paths can keep all of
            # the caller's result descriptors on its own stack.
            sites = {"early": 2, "prior-early": 2, "literal-guard": 3, "other-lives": 3}.get(name)
            if name in RETAINED or sites:
                styles = SPELLINGS + [("short-share", "share", "view ", "Descriptor"),
                                      ("full-share", "share", "", "view<Descriptor>")]
            for form, mode, prefix, kind in styles:
                retained = name in RETAINED and mode == "share"
                check = ""
                if name in ("exception", "second-throws") or (retained and name == "stale-checked"):
                    check = 'try { int32 bad=run(true,true);return 89; } catch(Signal.Bad err) { return 0; }'
                program = BODY.replace("THROW_TEST\n    return 0;", check or "return 0;")
                for token, replacement in (("BEFORE", before), ("BODY", body), ("ELSE", alternate),
                                           ("AFTER", after), ("PREFIX", prefix), ("BIND", kind)):
                    program = program.replace(token, replacement)
                if retained:
                    program = program.replace("run(true,false)!=17", f"run(true,false)!={RETAINED[name]}")
                if name == "literal-guard":
                    program = program.replace("if(yes)", "if(true)").replace("run(false,false)!=0", "run(false,false)!=17")
                key = f"{provider}-{name}-{form}"
                exe = work / key
                src = exe.with_suffix(".clyth")
                src.write_text(f"module-semantics: {mode}-by-default\n" + definitions + program)
                audit = name == "second-throws"
                verify = name in ("paired", "split", "split-live")
                ir = exe.with_suffix(".ll")
                result = subprocess.run([compiler, "build", src, *flags, *(["--emit-llvm", ir] if audit or verify or sites else []), "-o", exe],
                                        text=True, capture_output=True)
                if diagnostic and not retained:
                    # Share mode can join the two writes. It must reject
                    # the later read of the cleared slot. Copy mode still
                    # stops at the conditional ownership change itself.
                    joined_clear = name == "second-write" and mode == "share"
                    expected = "CLY2103" if joined_clear else diagnostic
                    if (result.returncode == 0 or expected not in result.stderr or
                            (joined_clear and "return value.tag;" not in result.stderr)):
                        raise RuntimeError(f"{key} expected {expected}\n{result.stderr}")
                    results[key] = {"diagnostic":result.stderr}
                    continue
                if result.returncode:
                    raise RuntimeError(f"{key}\n{result.stderr}")
                if verify:
                    # Check the structural rule even on SDK-only machines.
                    for block in re.split(r"^\w+:.*$",ir.read_text(),flags=re.M):
                        seen_instruction = False
                        for line in block.splitlines():
                            if " = phi " in line:
                                if seen_instruction:
                                    raise ValueError(f"late phi in {key}: {line}")
                            elif line.startswith("  ") and line.strip() and not line.strip().startswith(";"):
                                seen_instruction = True
                    if shutil.which("opt"):
                        subprocess.run(["opt","-passes=verify","-disable-output",ir],check=True)
                subprocess.run([exe], check=True)
                code = subprocess.check_output(["objcopy", "-O", "binary", "--only-section=.text", exe, "/dev/stdout"])
                results[key] = {"machineTextSha256":hashlib.sha256(code).hexdigest()}
                if sites:
                    function_ir = ir.read_text().split("define internal {i32,i1} @k.result.run(",1)[1].split("\n}",1)[0]
                    count = function_ir.count("call ptr @malloc(")
                    assert count == (0 if mode == "share" else sites), (key, count)
                    results[key]["heapSites"] = count
                if audit:
                    audit_result_slots(sdk, exe, ir.read_text())
                    results[key]["cleanupRuns"] = 3
            hashes = {results[f"{provider}-{name}-{form}"]["machineTextSha256"]
                      for form, mode, *_ in styles if not diagnostic or (name in RETAINED and mode == "share")}
            if sites and (provider == "imported" or name == "other-lives"):
                for current in ("share", "copy"):
                    group = {results[f"{provider}-{name}-{form}"]["machineTextSha256"]
                             for form, mode, *_ in styles if mode == current}
                    assert len(group) == 1, (provider, name, current)
            elif len(hashes) > 1:
                raise RuntimeError(f"code mismatch on {provider} {name}")
    (work / "results.json").write_text(json.dumps(results, indent=2)+"\n")
    print(f"{len(results)} local and imported factory decisions passed.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("sdk", type=Path)
    parser.add_argument("work", type=Path)
    args = parser.parse_args()
    qualify(args.sdk, args.work)
