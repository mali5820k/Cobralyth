#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 Muhammad H. Ali
# SPDX-License-Identifier: MIT
"""Check borrowed links, independently owned nodes, diagnostics and drop order."""
import argparse
import json
from pathlib import Path
import subprocess
from textwrap import indent

PREAMBLE = """int32 trace = 0;

struct Node {
    int32 id;
    view<Node> next;

    void on_free() {
        trace = trace * 10 + this.id;
    }
}

view<Node> hop(view<Node> node) {
    return node.next;
}

int32 visit() {
    Node a = new Node();
    Node b = new Node();
    a.id = 1;
    b.id = 2;
"""
END = """}

int32 main() {
    emitNumber(visit());
    emitByte(32);
    emitNumber(trace);
    return 0;
}
"""
# The digits in the second number give the exact destruction order. No
# destructor follows a view, even when a cycle remains at scope exit.
CASES = {
    "chain": ("a.next = b;\nBIND a.next;\nsaved.id = 3;\nreturn b.id;", "3 31", False),
    "self": ("a.next = a;\nBIND a.next;\nsaved.id = 4;\nreturn a.id;", "4 24", True),
    "cycle": ("a.next = b;\nb.next = a;\nBIND a.next;\nsaved.id = 3;\n"
              "return a.next.next.id * 10 + b.id;", "13 31", True),
    "helper": ("a.next = b;\nBIND hop(a);\nsaved.id = 3;\nreturn b.id;", "3 31", False),
    "lost": ("a.next = b;\nb = null;\nreturn a.next.id;", "CLY2101", False),
    "indirect": ("Node c = new Node();\na.next = b;\nb.next = c;\nc = null;\n"
                 "return a.next.next.id;", "CLY2101", False),
    "cycle-lost": ("a.next = b;\nb.next = a;\nb = null;\nreturn a.next.id;", "CLY2101", False),
    "empty": ("return a.next.id;", "CLY2103", False),
    "missing-hop": ("BIND hop(a);\nreturn saved.id;", "CLY2103", False),
    "missing-second-hop": ("a.next = b;\nreturn a.next.next.id;", "CLY2103", False),
    "three": ("Node c = new Node();\nc.id = 4;\na.next = b;\nb.next = c;\nc.next = a;\n"
              "BIND a.next;\nsaved.id = 3;\nreturn a.next.next.next.id;", "1 431", True),
    "retarget": ("a.next = b;\nBIND a.next;\na.next = a;\nsaved.id = 3;\n"
                 "return a.next.id * 10 + b.id;", "13 31", True),
    "helper-expiry": ("a.next = b;\nBIND hop(a);\nb = null;\nreturn saved.id;", "CLY2101", False),
}


def imported_link(compiler, work):
    """A hop returns the target, even though both objects have the same type."""
    module = work / "nodes.clyth"
    module.write_text("""struct Node {
    int32 id;
    view<Node> next;
}

view<Node> hop(view<Node> node) {
    return node.next;
}
""")
    interface = module.with_suffix(".cmod")
    subprocess.run([compiler, "build-module", module, "--name", "nodes", "-o", interface],
                   check=True, timeout=60)
    for mode, decl in [("copy", "view<Node> x = "), ("copy", "Node x = view "),
                       ("share", "Node x = ")]:
        for cleared in ("a", "b"):
            src = work / "caller.clyth"
            src.write_text(f"""module-semantics: {mode}-by-default
import nodes

int32 main() {{
    Node a = new Node();
    Node b = new Node();
    b.id = 42;
    a.next = b;
    {decl}hop(a);
    {cleared} = null;
    return x.id - 42;
}}
""")
            exe = src.with_suffix("")
            built = subprocess.run([compiler, "build", src, "--module", f"nodes={interface}",
                                    "-o", exe], text=True, capture_output=True, timeout=60)
            if cleared == "b" and mode == "copy":
                if built.returncode != 1 or "error[CLY2101]" not in built.stderr:
                    raise ValueError(f"{decl} should depend on b: {built.stderr}")
            else:
                built.check_returncode()
                subprocess.run([exe], check=True, timeout=5)
    print("6 imported field decisions passed")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("sdk", type=Path)
    parser.add_argument("out", type=Path)
    args = parser.parse_args()
    compiler = args.sdk.resolve() / "bin/clythc"
    work = args.out.resolve()
    work.mkdir(parents=True, exist_ok=True)
    imported_link(compiler, work)
    for mode, spelling in [("copy", "full"), ("copy", "short"), ("share", "implicit"),
                           ("share", "short"), ("share", "full")]:
        binding = {"full": "view<Node> saved = ", "short": "Node saved = view ",
                   "implicit": "Node saved = "}[spelling]
        for name, (body, expected, warn) in CASES.items():
            # In a sharing module an independently named result can take
            # over the last local lifetime. Removing a link target without
            # such a binding is still rejected by the "lost" case.
            if mode == "share" and name == "helper-expiry":
                expected = "2 21"
            exe = work / f"{mode}-{spelling}-{name}"
            src = exe.with_suffix(".clyth")
            code = indent(body.replace("BIND ", binding), "    ")
            src.write_text(f"module-semantics: {mode}-by-default\n" + PREAMBLE + code + "\n" + END)
            result = subprocess.run([compiler, "check", src], capture_output=True, text=True, timeout=30)
            exe.with_suffix(".json").write_text(result.stdout)
            codes = [d["code"] for d in json.loads(result.stdout)["diagnostics"]]
            if expected.startswith("CLY"):
                if result.returncode != 1 or expected not in codes:
                    raise ValueError(f"{src} expected {expected}, got {codes}")
                continue
            if result.returncode or codes.count("CLY3303") != int(warn):
                raise ValueError(f"{src} unexpected diagnostics {codes}")
            built = subprocess.run([compiler, "build", src, "-o", exe], capture_output=True, text=True,
                                   check=True, timeout=60)
            if ("CLY3303" in built.stderr) != warn:
                raise ValueError(f"{src} build diagnostics {built.stderr}")
            output = subprocess.check_output([exe], text=True, timeout=5)
            if output != expected:
                raise ValueError(f"{src} expected {expected}, got {output}")
        print(mode, spelling, len(CASES), "passed", flush=True)


if __name__ == "__main__":
    main()
