# SPDX-FileCopyrightText: 2022 Muhammad H. Ali (mali5820k)
# SPDX-License-Identifier: MIT
"""Check native editor diagnostics against the public compiler over LSP stdio."""
import argparse
import json
import os
from pathlib import Path
import subprocess

ROOT = Path(__file__).resolve().parents[2]


def send(stream, method, params, request_id=None):
    message = dict(jsonrpc="2.0", method=method, params=params)
    if request_id is not None:
        message["id"] = request_id
    body = json.dumps(message).encode()
    stream.write(f"Content-Length: {len(body)}\r\n\r\n".encode() + body)
    stream.flush()


def receive(stream):
    headers = {}
    while True:
        line = stream.readline()
        if not line:
            raise EOFError("language server closed its output")
        if line == b"\r\n":
            break
        name, value = line.decode().split(":", 1)
        headers[name.lower()] = value.strip()
    return json.loads(stream.read(int(headers["content-length"])))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("out", type=Path)
    parser.add_argument("--compiler", type=Path, required=True)
    parser.add_argument("--lsp", type=Path, help="exercise an already packaged stdio server")
    parser.add_argument("--language-gates", action="store_true")
    args = parser.parse_args()
    out = args.out.resolve()
    out.mkdir(parents=True, exist_ok=True)
    compiler = args.compiler.resolve(strict=True)
    tmp = out / "tmp"
    tmp.mkdir(exist_ok=True)
    env = dict(os.environ, CLYTH_LSP_COMPILER=str(compiler), TMPDIR=str(tmp))
    env.setdefault("GOCACHE", str(out / "go-cache"))
    lsp = args.lsp.resolve(strict=True) if args.lsp else out / "clyth-lsp"
    if not args.lsp:
        subprocess.run(["go", "build", "-buildvcs=false", "-trimpath", "-o", lsp, "./cmd/clyth-lsp"],
                   cwd=ROOT / "lsp/server", env=env, check=True)
    mod = out / "support.cmod"
    definition = out / "support.clyth"
    definition.write_text("int32 libraryNumber() { return 42; }\n")
    subprocess.run([compiler, "build-module", definition, "--name", "support", "-o", mod],
                   cwd=out, env=env, check=True)
    server = subprocess.Popen([lsp], cwd=out, env=env, stdin=subprocess.PIPE, stdout=subprocess.PIPE)
    editor = out / "unsaved.clyth"
    # The saved editor copy is stale. The project contains a second canonical
    # source file and one independently built dependency.
    editor.write_text("uncompilable saved contents")
    (out/"sibling.clyth").write_text("int32 checkedNumber(int32 n) { return n-42; }\n")
    (out/"sources.txt").write_text("sibling.clyth\nunsaved.clyth\n")
    uri = editor.as_uri()
    binding = f"support={mod}"
    try:
        send(server.stdin, "initialize", {"initializationOptions": {"compilerModules": [binding]}}, 1)
        assert receive(server.stdout)["id"] == 1
        source = """import support
struct Person : Protocols(Copyable<Person>) {
    string name;
    Person deepCopy() { Person p=new Person(); p.name=this.name; return p; }
}
int32 main() {
    Vector<Person> people=new Vector<Person>(); people.push(new Person());
    view<Person> person=people[0];
    people.clear();
    string marker="😀"; person.name="Alice"; if (marker.length == 0) { return 1; }
    return checkedNumber(libraryNumber());
}
"""
        def cli_check(text, status):
            cmd = subprocess.run([compiler, "check", out, "--buffers-stdin", "--module", binding],
                                 cwd=out, env=env, input=json.dumps({str(editor):text}), text=True, capture_output=True)
            assert cmd.returncode == status, (cmd.stdout, cmd.stderr)
            return json.loads(cmd.stdout)["diagnostics"]

        expected = cli_check(source, 1)
        send(server.stdin, "textDocument/didOpen", {"textDocument": {"uri": uri, "languageId": "clyth", "version": 1, "text": source}})
        actual = receive(server.stdout)["params"]["diagnostics"]
        assert actual == expected and len(actual) == 1, actual
        diag = actual[0]
        assert diag["code"] == "CLY2101" and diag["range"]["start"] == {"line":9, "character":24}, diag
        assert [r["location"]["range"]["start"]["line"] for r in diag["relatedInformation"]] == [6, 7, 8]
        send(server.stdin, "textDocument/codeAction", {"textDocument": {"uri": uri}, "range": diag["range"],
                                                      "context": {"diagnostics": actual}}, 2)
        actions = receive(server.stdout)["result"]
        assert len(actions) == 1, actions
        change = actions[0]["edit"]["documentChanges"][0]
        assert change["textDocument"] == {"uri": uri, "version": 1}
        edit, = change["edits"]
        lines = source.splitlines(keepends=True)
        a, b = edit["range"]["start"], edit["range"]["end"]
        assert a["line"] == b["line"] == 7
        lines[7] = lines[7][:a["character"]] + edit["newText"] + lines[7][b["character"]:]
        corrected = "".join(lines)
        assert cli_check(corrected, 0) == []
        send(server.stdin, "textDocument/didChange", {"textDocument": {"uri": uri,"version": 2}, "contentChanges": [{"text": corrected}]})
        assert receive(server.stdout)["params"] == {"uri":uri, "version":2, "diagnostics":[]}
        # Check a different manifest member through the same open overlay.
        peer_uri=(out/"sibling.clyth").as_uri()
        line=next(i for i,x in enumerate(corrected.splitlines()) if 'return checkedNumber' in x)
        col=corrected.splitlines()[line].index("checkedNumber")+2
        request={"textDocument":{"uri":uri}, "position":{"line":line,"character":col}}
        send(server.stdin,"textDocument/definition",request,9)
        locations=receive(server.stdout)["result"]
        assert locations and locations["uri"]==peer_uri, locations
        send(server.stdin,"textDocument/hover",request,10)
        assert "checkedNumber" in str(receive(server.stdout)["result"])
        call=dict(request,position={"line":line,"character":col+len("checkedNumber")-1})
        send(server.stdin,"textDocument/signatureHelp",call,11)
        assert "checkedNumber" in str(receive(server.stdout)["result"])
        peer=(out/"sibling.clyth").as_uri()
        send(server.stdin,"textDocument/didOpen",{"textDocument":{"uri":peer,"version":1,"languageId":"clyth",
            "text":"int32 otherName(int32 n) { return n-42; }"}})
        updates={params["uri"]:params for params in (receive(server.stdout)["params"] for _ in range(2))}
        assert updates[uri]["version"]==2 and updates[uri]["diagnostics"], updates
        assert updates[peer]["diagnostics"]==[], updates
        send(server.stdin,"textDocument/didClose",{"textDocument":{"uri":peer}})
        assert receive(server.stdout)["params"]=={"uri":peer,"diagnostics":[]}
        assert receive(server.stdout)["params"]=={"uri":uri,"version":2,"diagnostics":[]}
        arrays = (ROOT/'examples/array-types/main.clyth').read_text()
        assert cli_check(arrays, 0) == []
        send(server.stdin, "textDocument/didChange", {"textDocument": {"uri": uri, "version": 3}, "contentChanges": [{"text": arrays}]})
        assert receive(server.stdout)["params"] == {"uri": uri, "version": 3, "diagnostics": []}
        send(server.stdin, "textDocument/documentSymbol", {"textDocument": {"uri": uri}}, 12)
        assert "makeArray" in {sym["name"] for sym in receive(server.stdout)["result"]}
        language_reports = {}
        if args.language_gates:
            cases = [
                ('exception Family { Leaf }\nint32 main() { raise Family.Lef("x"); }', 1, 'CLY2301'),
                ('exception E { Leaf }\nint32 main() { try { raise E.Leaf("x"); } catch (Exception a) { return 0; } catch (E.Leaf b) { return 1; } }', 0, 'CLY3301'),
                ((ROOT/'tests/conformance/routine-loan-call.clyth').read_text(), 1, 'CLY2201')]
            for version,(text,status,code) in enumerate(cases,4):
                expected = cli_check(text,status)
                assert any(d['code']==code and d.get('relatedInformation') and d['data']['hints']
                           for d in expected), expected
                send(server.stdin,"textDocument/didChange",{"textDocument":{"uri":uri,"version":version},
                    "contentChanges":[{"text":text}]})
                actual=receive(server.stdout)["params"]
                assert actual=={"uri":uri,"version":version,"diagnostics":expected}, actual
                language_reports[code] = actual["diagnostics"]
        send(server.stdin, "textDocument/didClose", {"textDocument": {"uri":uri}})
        assert receive(server.stdout)["params"] == {"uri":uri, "diagnostics":[]}
        send(server.stdin, "shutdown", {}, 3)
        assert receive(server.stdout)["id"] == 3
        send(server.stdin, "exit", {})
        server.stdin.close()
        assert server.wait(timeout=5) == 0
        (out / "editor.json").write_text(json.dumps(dict(diagnostic=diag, action=actions[0],
            compiler=str(compiler), server=str(lsp), unsavedProjectPeerRechecked=True,
            languageGateDiagnostics=language_reports),indent=2)+"\n")
    finally:
        if server.poll() is None:
            server.kill()
        server.wait()


if __name__ == "__main__":
    main()
