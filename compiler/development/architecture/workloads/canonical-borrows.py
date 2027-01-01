#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 Muhammad H. Ali
# SPDX-License-Identifier: MIT
"""Test aliases in the actual consolidated packages, with independent outcomes."""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from canonical_tools import unpack


def check(cc, store, work):
    work.mkdir(parents=True)
    sources = unpack(store, work / "packages", {"clyth-gui", "c-openssl", "clyth-http"})
    def module(name, source, args):
        output = work / (name + ".cmod")
        subprocess.run([cc, "build-module", source, "--no-packages", "--name", name,
                        *args, "-o", output], check=True, cwd=work)
        return [*args, "--module", name + "=" + str(output)]
    gui = module("clyth-gui", sources["clyth-gui"], [])
    http = module("clyth-http", sources["clyth-http"], module("c-openssl", sources["c-openssl"], []))
    helper = work / "relay.clyth"
    helper.write_text("""module-semantics: copy-by-default
import clyth-gui
void renameLabel(view<GuiWindow> panel,int32 id) { panel.setText(id,"edited"); }
view<GuiWindow> observe(view<GuiWindow> window) {
    return window;
}
""")
    gui = module("label-relay", helper, gui)
    results = {}
    def test(label, flags, body, expected):
        src = work / (label + ".clyth")
        src.write_text(body)
        exe = work / label
        result = subprocess.run([cc, "build", src, "--no-packages", *flags, "-o", exe],
                                text=True, capture_output=True, cwd=work)
        log = result.stdout + result.stderr
        src.with_suffix(".log").write_text(log)
        if expected == "CLY2101":
            assert result.returncode > 0 and expected in log, (label, log)
            results[label] = expected
        else:
            assert result.returncode == 0, (label, log)
            subprocess.run([exe], check=True, cwd=work)
            code = subprocess.check_output(["objcopy", "--only-section=.text", "-O", "binary", exe, "/dev/stdout"])
            assert code
            results[label] = hashlib.sha256(code).hexdigest()
        (work / "results.json").write_text(json.dumps(results, indent=2) + "\n")
    for spelling, mode, binding in (
        ("implicit", "share-by-default", "{} {}={};"),
        ("short", "copy-by-default", "{} {}=view {};"),
        ("full", "copy-by-default", "view<{}> {}={};"),
    ):
        pre = f"module-semantics: {mode}\n"
        window = pre + """import clyth-gui
import label-relay
int32 main() {
    GuiWindow left=new GuiWindow();
    GuiWindow right=new GuiWindow();
    int32 x=left.label(left.root(),"left");
    int32 y=right.label(right.root(),"right");
    """ + binding.format("GuiWindow", "a", "left") + binding.format("GuiWindow", "b", "observe(a)") + """
    a=right;
    renameLabel(b,x);
    a.setText(y,"updated");
    if (left.text(x)!="edited" || right.text(y)!="updated") { return 1; }
    a=null; right=null;
    if (b.text(x)!="edited") { return 2; }
    return 0;
}
"""
        test("window-" + spelling, gui, window, 0)
        test("window-source-ended-" + spelling, gui, window.replace("right=null;", "left=null;"),
             0 if mode == "share-by-default" else "CLY2101")
        test("window-stale-" + spelling, gui, window.replace("right=null;", "left=new GuiWindow();"), "CLY2101")
        req = pre + """import clyth-http
int32 main() {
    HttpRequest request=new HttpRequest();
    request.headerNames.push("x-local"); request.headerValues.push("one");
    """ + binding.format("HttpRequest", "a", "request") + binding.format("HttpRequest", "b", "a") + """
    b.headerValues[0]="two";
    if (request.header("x-local")!="two") {return 1;}
    """ + binding.format("Vector<string>", "names", "a.headerNames") + binding.format("Vector<string>", "old", "b.headerValues") + """
    if (old[0]!="two") {return 2;}
    Vector<string> next=new Vector<string>(); next.push("three");
    request.headerValues=next;
    if (names[0]!="x-local" || a.headerValue(0)!="three" || b.headerValue(0)!="three") {return 3;}
    return 0;
}
"""
        test("headers-" + spelling, http, req, 0)
        test("headers-stale-" + spelling, http, req.replace("return 0;", 'if (old[0]=="two") {return 4;} return 0;'), "CLY2101")
    for label in ("window", "headers"):
        assert len({results[label + "-" + spell] for spell in ("implicit", "short", "full")}) == 1, results
    print("GUI aliases and HTTP field views passed all 15 decisions with identical code for equivalent borrows.")


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    for arg in ("compiler", "store", "work"):
        p.add_argument(arg, type=Path)
    opt = p.parse_args()
    check(opt.compiler.absolute(), opt.store.resolve(), opt.work.resolve())
