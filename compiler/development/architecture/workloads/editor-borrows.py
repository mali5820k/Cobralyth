#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 Muhammad H. Ali
# SPDX-License-Identifier: MIT
"""Compare installed CLI and LSP decisions and proposed edits in unsaved modules."""
import argparse
import json
import os
from pathlib import Path
import runpy
import subprocess

ROOT = Path(__file__).resolve().parents[4]
rpc = runpy.run_path(str(ROOT / "tests/release/check-editor.py"))
SOURCE = """struct Person : Protocols(Copyable<Person>) {
    int32 value;
    Person deepCopy(){Person p=new Person();p.value=this.value;return p;}
}
int32 main(){
    Vector<Person> rows=new Vector<Person>(); rows.push(new Person());
    DECLARATION
    rows.clear();
    return alias.value;
}
"""


def run_case(folder, label, sdk, lsp, mode, decl, stale, override=None):
    folder.mkdir(parents=True)
    path = folder / "main.clyth"
    uri = path.as_uri()
    (folder / "project.json").write_text(json.dumps({"Build":{"ModuleSemantics":mode}}))
    (folder / "sources.txt").write_text("main.clyth\n")
    path.write_text("incomplete saved source\n")
    prefix = "" if override is None else "module-semantics: " + override + "\n"
    sample = prefix + SOURCE.replace("DECLARATION", decl)
    cli = sdk / "bin/clythc"

    def check(text, status):
        p = subprocess.run([cli, "check", folder, "--buffers-stdin"], cwd=folder,
                           input=json.dumps({str(path):text}), capture_output=True, text=True)
        assert p.returncode == status, (label, p.stdout, p.stderr)
        return json.loads(p.stdout)["diagnostics"]

    expected = check(sample, int(stale))
    server = subprocess.Popen([lsp], cwd=folder, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                              env={**os.environ, "CLYTH_LSP_COMPILER":str(cli)})
    send, receive = rpc["send"], rpc["receive"]
    try:
        send(server.stdin, "initialize", {}, 1)
        assert receive(server.stdout)["id"] == 1
        send(server.stdin,"textDocument/didOpen",{"textDocument":{"uri":uri,"languageId":"clyth","version":1,"text":sample}})
        assert receive(server.stdout)["params"]["diagnostics"] == expected
        actions = []
        if stale:
            error, = expected
            rows = sample.splitlines()
            loc = error["range"]["start"]
            assert error["code"] == "CLY2101" and rows[loc["line"]][loc["character"]:].startswith("alias.")
            witnesses = [rows[x["location"]["range"]["start"]["line"]] for x in error["relatedInformation"]]
            assert any("rows.clear()" in x for x in witnesses) and any(decl in x for x in witnesses)
            assert any("Vector<Person> rows" in x for x in witnesses), (label, witnesses)
            send(server.stdin, "textDocument/codeAction", {"textDocument":{"uri":uri}, "range":error["range"],
                 "context":{"diagnostics":expected}}, 2)
            actions = receive(server.stdout)["result"]
            for action in actions:
                text = sample.splitlines(keepends=True)
                document, = action["edit"]["documentChanges"]
                edit, = document["edits"]
                a, b = edit["range"]["start"], edit["range"]["end"]
                assert a["line"] == b["line"] and document["textDocument"] == {"uri":uri,"version":1}
                i = a["line"]
                text[i] = text[i][:a["character"]] + edit["newText"] + text[i][b["character"]:]
                assert check("".join(text), 0) == [], (label, action)
            if (override or mode) == "share-by-default":
                assert any("deepCopy()" in h for h in error["data"]["hints"]), label
            elif decl.startswith("view<"):
                assert actions, label
        else:
            assert expected == [], label
        corrected = prefix + SOURCE.replace("DECLARATION", "Person alias=rows[0].deepCopy();")
        assert check(corrected, 0) == []
        send(server.stdin,"textDocument/didChange",{"textDocument":{"uri":uri,"version":2},"contentChanges":[{"text":corrected}]})
        assert receive(server.stdout)["params"]["diagnostics"] == []
        send(server.stdin,"shutdown",{},3)
        assert receive(server.stdout)["id"] == 3
        send(server.stdin,"exit",{})
        assert server.wait(timeout=5) == 0
        return {"expectedStale":stale, "diagnostics":expected, "actions":actions}
    finally:
        if server.poll() is None:
            server.kill()
        server.wait()


if __name__ == "__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("sdk", type=Path)
    p.add_argument("out", type=Path)
    p.add_argument("--lsp", type=Path, help="installed language server for testing an uninstalled SDK")
    a=p.parse_args()
    lsp=(a.lsp or a.sdk / "bin/clyth-lsp").resolve(strict=True)
    cases = {}
    for mode in ["copy-by-default", "share-by-default"]:
        for name, decl in [("plain", "Person alias=rows[0];"), ("short", "Person alias=view rows[0];"),
                           ("full","view<Person> alias=rows[0];")]:
            label = mode+"-"+name
            cases[label] = run_case(a.out.resolve()/label,label,a.sdk.resolve(),lsp,mode,decl,
                                    name!="plain" or mode=="share-by-default")
        override = "copy-by-default" if mode=="share-by-default" else "share-by-default"
        label = mode+"-override"
        cases[label] = run_case(a.out.resolve()/label,label,a.sdk.resolve(),lsp,mode,"Person alias=rows[0];",
                                override=="share-by-default",override)
    (a.out/"results.json").write_text(json.dumps(cases,indent=2)+"\n")
    print(len(cases), "unsaved CLI/LSP projects passed, including overrides and checked independent-copy edits.")
