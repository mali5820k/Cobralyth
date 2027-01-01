#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 Muhammad H. Ali
# SPDX-License-Identifier: MIT
"""Exercise the combined public HTTP API and its lower-level H2O entry points."""
from pathlib import Path
import argparse
import hashlib
import json
import subprocess
import sys

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[3]
sys.path.insert(0, str(HERE.parent))
from canonical_tools import unpack

MODES = ("copy-by-default", "share-by-default")


def build(cc, store, work):
    work.mkdir(parents=True)
    packages = unpack(store, work / "packages", {"c-openssl", "clyth-http"})
    http = packages["clyth-http"]
    tls = work / "c-openssl.cmod"
    def run(*args):
        subprocess.run(args, check=True, cwd=work)
    run(cc, "build-module", packages["c-openssl"], "--no-packages", "--name", "c-openssl", "-o", tls)
    dependency = ["--module", f"c-openssl={tls}"]
    service = (http / "examples/web/service.clyth").read_text()
    template = (ROOT / "packages/native/tests/h2wire.clyth").read_text().replace("import h2wire", "import clyth-http")
    receipts = {}
    for mode in MODES:
        directory = work / mode
        directory.mkdir()
        module = directory / "clyth-http.cmod"
        (http / "project.json").write_text(json.dumps({"Build": {"ModuleSemantics": mode}}))
        run(cc, "build-module", http, "--no-packages", "--name", "clyth-http", *dependency, "-o", module)
        assert json.loads(Path(str(module) + ".target.json").read_bytes())["moduleSemantics"] == mode
        flags = [*dependency, "--module", f"clyth-http={module}", "--no-packages"]
        for caller in MODES:
            path = directory / (caller + ".clyth")
            path.write_text(f"module-semantics: {caller}\n" + service)
            run(cc, "build", path, *flags, "-o", path.with_suffix(""))
        code = {}
        for spelling, caller, alias, loan in (
            ("typed", MODES[0], "view<H2Buffer> peer=buffer;", "view<vector<uint8>> storage=peer.data();"),
            ("short", MODES[0], "H2Buffer peer=view buffer;", "vector<uint8> storage=view peer.data();"),
            ("shared", MODES[1], "H2Buffer peer=buffer;", "vector<uint8> storage=peer.data();"),
        ):
            source = directory / (spelling + ".clyth")
            body = template.replace("buffer.initialCapacity=8;", alias + " peer.initialCapacity=8;")
            body = body.replace("view<vector<uint8>> storage=buffer.data();", loan)
            assert alias in body and loan in body
            source.write_text(f"module-semantics: {caller}\n" + body)
            exe = directory / spelling
            run(cc, "build", source, *flags, "-o", exe)
            run(exe)
            text = subprocess.check_output(["objcopy", "-O", "binary", "--only-section=.text", exe, "/dev/stdout"])
            assert text
            code[spelling] = hashlib.sha256(text).hexdigest()
            stale = directory / (spelling + "-stale.clyth")
            stale.write_text(source.read_text().replace("    return 0;", "    peer=null; buffer=null; return storage.size();"))
            result = subprocess.run([cc, "check", stale, *flags], cwd=work, capture_output=True, text=True)
            stale.with_suffix(".log").write_text(result.stderr + result.stdout)
            assert result.returncode and "CLY2101" in result.stderr + result.stdout, result
        assert len(set(code.values())) == 1, code
        receipts[mode] = code
        print("Passed both callers, three H2O borrows, three stale controls and identical machine code for", mode, flush=True)
    (work / "code.json").write_text(json.dumps(receipts, indent=2) + "\n")


def wire(work):
    sys.path.insert(0, str(ROOT / "tests/release/installed-packages"))
    from exercise import test_web
    rows = {lib + "/" + app: test_web(work / lib / app) for lib in MODES for app in MODES}
    (work / "wire.json").write_text(json.dumps(rows, indent=2) + "\n")
    print("Four HTTP/1.1 and HTTP/2 service combinations passed.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("compiler", type=Path)
    parser.add_argument("store", type=Path)
    parser.add_argument("work", type=Path)
    parser.add_argument("--wire", action="store_true")
    args = parser.parse_args()
    if args.wire:
        wire(args.work.resolve())
    else:
        build(args.compiler.absolute(), args.store.resolve(), args.work.resolve())
