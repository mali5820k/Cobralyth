#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 Muhammad H. Ali
# SPDX-License-Identifier: MIT
"""Exercise vector invalidation with an independent destructor trace for each path."""
import argparse
import hashlib
from pathlib import Path
import re
import subprocess
from textwrap import indent

FORMS = ("copy-short", "copy-full", "share-implicit", "share-short", "share-full")
PRELUDE = """exception Stop { Done, Early }
int32 trace = 0;

struct Row {
    int32 id;
    void on_free() {
        trace = trace * 10 + this.id;
    }
}
"""
SETUP = """Row first = new Row();
first.id = 1;
rows.push(first);
Row second = new Row();
second.id = 2;
rows.push(second);
"""
RUN = """int32 main() {
    int32 n = 0;
    while (n < 4) {
        trace = 0;
        try {
            emitNumber(visit(n));
        } catch (Stop.Done e) {
            emitNumber(99);
        }
        emitByte(32);
        emitNumber(trace);
        emitByte(32);
        if (n == 0) { n = 1; } else { n = n + 2; }
    }
    return 0;
}
"""


def source(form, layout, body):
    """Change only the spelling of each borrow. Keep ownership and mutations fixed."""
    mode, style = form.split("-")
    decl = PRELUDE
    setup = "" if layout == "empty" else SETUP
    if layout == "holder":
        decl += "struct Holder { view<Row> row; }\n"
    if layout == "dense":
        decl = decl.replace("int32 id;", "int32 id;\n    Vector<int32> data;")
        for item, value in (("first", 11), ("second", 22)):
            push = f"rows.push({item});"
            setup = setup.replace(push, f"{item}.data.push({value});\n{push}")
    binding = {"short": r"\1 \2 = view ", "full": r"view<\1> \2 = ", "implicit": r"\1 \2 = "}
    body = re.sub(r"BIND ([\w<>]+) (\w+) = ", binding[style], body)
    body = body.replace("REBIND saved = ", "saved = view " if style == "short" else "saved = ")
    code = "Vector<Row> rows = new Vector<Row>();\n" + setup + "int32 i = 0;\n" + body
    return (f"module-semantics: {mode}-by-default\n" + decl + "\nint32 visit(int32 n) {\n"
            + indent(code, "    ") + "\n}\n\n" + RUN)


def check(sdk, work, form, layout, body, expected, audit):
    path = work / form
    src = path.with_suffix(".clyth")
    src.write_text(source(form, layout, body))
    build = subprocess.run([sdk / "bin/clythc", "build", src, "-o", path],
                           capture_output=True, text=True, timeout=90)
    path.with_suffix(".log").write_text(build.stdout + build.stderr)
    if expected.startswith("CLY"):
        if build.returncode != 1 or f"error[{expected}]" not in build.stderr:
            raise ValueError(f"{src}: expected {expected}, got {build.stderr}")
        return None
    if build.returncode:
        raise ValueError(f"{src}: {build.stderr}")
    actual = subprocess.check_output([path], text=True, timeout=5).strip()
    if actual != expected:
        raise ValueError(f"{src}: expected {expected}, got {actual}")
    if audit:
        result = subprocess.run([sdk / "bin/clyth-memcheck", src], capture_output=True,
                                text=True, timeout=90, check=True)
        if result.stdout.strip() != expected or "0 live blocks" not in result.stderr:
            raise ValueError(f"{src}: {result}")
    code = subprocess.check_output(["objcopy", "-O", "binary", "--only-section=.text", path, "/dev/stdout"])
    return hashlib.sha256(code).hexdigest()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("sdk", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--audit", action="store_true", help="also run every positive case under clyth-memcheck")
    args = parser.parse_args()
    cases = Path(__file__).with_suffix(".cases").read_text().strip().split("\n\n")
    accepted = 0
    for case in cases:
        header, body = case.split("\n", 1)
        label, layout, _, expected = header.split(" ", 3)
        work = args.output.resolve() / label.strip("[]")
        work.mkdir(parents=True, exist_ok=True)
        hashes = {check(args.sdk.resolve(), work, form, layout, body, expected, args.audit)
                  for form in FORMS}
        if len(hashes) != 1:
            raise ValueError(f"{label} emitted different instruction streams: {hashes}")
        accepted += None not in hashes
        print(label, expected, flush=True)
    print(f"{len(cases)*5} decisions, {accepted*5} executions, {(len(cases)-accepted)*5} rejections.")


if __name__ == "__main__":
    main()
