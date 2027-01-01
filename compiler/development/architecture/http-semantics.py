#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 Muhammad H. Ali
# SPDX-License-Identifier: MIT
"""Exercise the published web API across module defaults on one loopback TCP stream."""

import argparse
from http.server import BaseHTTPRequestHandler, HTTPServer
import itertools
import json
import os
from pathlib import Path
import re
import subprocess
import threading
import time
from zipfile import ZipFile

from build import HERE, ROOT, digest, write_json

MODES = ("copy-by-default", "share-by-default")
STYLE = ("drop-owner", "close-descriptor")
CASES = tuple(itertools.product(MODES, MODES, STYLE))


def stage_sources(archives, work, web_release=None):
    pins = json.loads((ROOT / "packages/official-sources.lock.json").read_text())["packages"]
    for module in ("h2wire", "web"):
        pin = pins[module]
        archive = archives / pin["url"].rsplit("/", 1)[1]
        expected = pin["sha256"]
        if module == "web" and web_release is not None:
            row = json.loads(web_release.read_bytes())
            if row["name"] != "web" or row["dependencies"] != ["h2wire@0.1.0"]:
                raise ValueError("HTTP qualification requires web with the pinned h2wire ABI")
            archive = web_release.parent / row["source"].rsplit("/", 1)[-1]
            expected = row["sourceSha256"]
        if digest(archive) != expected:
            raise ValueError(f"archive differs from the official source pin: {archive}")
        target = work / module
        target.mkdir(exist_ok=True)
        with ZipFile(archive) as release:
            for entry in release.infolist():
                name = Path(entry.filename)
                if name.is_absolute() or ".." in name.parts or (entry.external_attr >> 16) & 0o170000 == 0o120000:
                    raise ValueError(f"unexpected package source member: {entry.filename}")
            release.extractall(target)
        notices = target / "ExternalLicenses.json"
        if notices.is_file():
            (target / "sources.txt.licenses.json").write_bytes(notices.read_bytes())


def mode_manifest(directory, mode):
    write_json(directory / "project.json", {"Build": {"ModuleSemantics": mode}})


def case_name(caller, library, style):
    return f"caller-{caller.split('-')[0]}-web-{library.split('-')[0]}-{style}"


def verify_h2_frames(run, exe, work, bindings):
    template = (ROOT / "packages/native/tests/h2wire.clyth").read_text()
    instructions = {}
    for label, mode, alias, storage in (
        ("typed", MODES[0], "view<H2Buffer> peer=buffer;", "view<vector<uint8>> storage=peer.data();"),
        ("short", MODES[0], "H2Buffer peer=view buffer;", "vector<uint8> storage=view peer.data();"),
        ("shared", MODES[1], "H2Buffer peer=buffer;", "vector<uint8> storage=peer.data();"),
    ):
        code = template.replace("buffer.initialCapacity=8;", alias + " peer.initialCapacity=8;")
        code = code.replace("view<vector<uint8>> storage=buffer.data();", storage)
        source = work / f"h2-frames-{label}.clyth"
        source.write_text(f"module-semantics: {mode}\n" + code)
        program = source.with_suffix("")
        run(exe, "build", source, *bindings, "-o", program)
        run(program)
        from hashlib import sha256
        text = subprocess.check_output(["objcopy", "-O", "binary", "--only-section=.text", program, "/dev/stdout"])
        assert text
        instructions[label] = sha256(text).hexdigest()
        stale = source.with_stem(source.stem + "-stale")
        stale.write_text(source.read_text().replace("    return 0;", "    peer=null; buffer=null; return storage.size();"))
        result = run(exe, "build", stale, *bindings, "-o", stale.with_suffix(""),
                     check=False, capture_output=True, text=True)
        assert result.returncode and "CLY2101" in result.stderr, result.stderr
        stale.with_suffix(".log").write_text(result.stderr)
    assert len(set(instructions.values())) == 1, instructions
    write_json(work / "h2-frame-code.json", instructions)


def build_published_services(run, exe, work, dependency):
    """Exercise the complete service shipped in the pinned package."""
    service = (work / "web/examples/service.clyth").read_text()
    rows = {}
    for caller, library in itertools.product(MODES, MODES):
        name = f"published-{caller.split('-')[0]}-{library.split('-')[0]}"
        source = work / (name + ".clyth")
        source.write_text(f"module-semantics: {caller}\n" + service)
        app = source.with_suffix("")
        run(exe, "build", source, *dependency, "--module", f"web={work / ('web-'+library+'.cmod')}", "-o", app)
        rows[name] = {"caller": caller, "library": library, "binary": digest(app)}
    write_json(work / "published-services.json", rows)


def exercise_published_services(work):
    # Use the released package integration test's independent HTTP/1.1 and
    # prior-knowledge HTTP/2 clients, including response bodies and middleware.
    import sys
    sys.path.insert(0, str(ROOT / "tests/release/installed-packages"))
    from exercise import test_web
    rows = json.loads((work / "published-services.json").read_bytes())
    for name, row in rows.items():
        app = work / name
        assert digest(app) == row["binary"]
        row["wire"] = test_web(app)
    write_json(work / "published-service-wire.json", rows)
    print(f"Verified plaintext HTTP/2 and HTTP/1.1 for {len(rows)} complete published service builds.")


def prepare(sdk, archives, work, headers_only=False, web_release=None):
    exe = sdk / "bin/clythc"
    cc = sdk / "libexec/zig-c.sh"
    lib = sdk / "lib"
    work.mkdir(parents=True, exist_ok=True)
    stage_sources(archives, work, web_release)
    env = os.environ | {"TMPDIR": str(work), "ZIG_GLOBAL_CACHE_DIR": str(work / "zig-global"),
                        "ZIG_LOCAL_CACHE_DIR": str(work / "zig-local"),
                        "CLYTH_ZIG_TARGET": os.uname().machine + "-linux-musl", "CLYTH_PRODUCTION_LTO": "off"}

    def run(*args, check=True, **kwargs):
        return subprocess.run(args, cwd=work, env=env, check=check, **kwargs)

    h2 = work / "h2wire.cmod"
    mode_manifest(work / "h2wire", MODES[0])
    run(exe, "build-module", work / "h2wire", "--name", "h2wire", "-o", h2)
    dependency = ("--module", f"h2wire={h2}")
    verify_h2_frames(run, exe, work, dependency)
    for mode in MODES:
        source = work / "web"
        mode_manifest(source, mode)
        module = work / f"web-{mode}.cmod"
        run(exe, "build-module", source, "--name", "web", *dependency, "-o", module)
        expected = "C" if mode == MODES[0] else "S"
        saved_mode = subprocess.check_output(["ar", "p", module, "module.bind"], text=True).splitlines()[0].split()[-1]
        assert saved_mode == expected

    template = (HERE / "http-semantics-client.clyth").read_text()
    verify_headers(run, exe, work, dependency, template)
    verify_sharing(run, exe, cc, lib, work, dependency)
    verify_field_joins(run, exe, cc, lib, work, dependency)
    verify_field_loops(run, exe, cc, lib, work, dependency)
    verify_numeric_loops(run, exe, work)
    verify_owner_joins(run, exe, cc, lib, work, dependency)
    verify_h2buffer_rebinding(run, exe, work, dependency)
    verify_composed_ownership(run, exe, cc, lib, work, dependency)
    if headers_only:
        return

    build_published_services(run, exe, work, dependency)
    audit = work / "socket-audit.o"
    run(cc, "-c", HERE / "http-semantics-audit.c", "-o", audit)
    build_times = {}
    for caller, library, style in CASES:
        directory = work / case_name(caller, library, style)
        directory.mkdir(exist_ok=True)
        mode_manifest(directory, caller)
        alias = "view<TcpSocket> secondName=socket;" if caller == MODES[0] else "TcpSocket secondName=socket;"
        source = template.replace("view<TcpSocket> secondName=socket;", alias)
        if caller == MODES[1]:
            for binding in ("prior", "active"):
                source = source.replace(f" {binding}=view ", f" {binding}=")
            source = source.replace("view<Vector<string>> values=active.headerValues;",
                                    "Vector<string> values=active.headerValues;")
        if style == STYLE[0]:
            request_alias = "HttpRequest baseAlias=view base;" if caller == MODES[0] else "HttpRequest baseAlias=base;"
            source = source.replace("view<HttpRequest> baseAlias=base;", request_alias)
        if style == "close-descriptor":
            source = source.replace("    socket=null;", """    view<TcpSocket> afterClose=socket;
    if (socket.close()!=0 || afterClose.open()) { return 10; }""")
        (directory / "main.clyth").write_text(source)
        helper = work / ("http-borrow-helper-" + library.split("-")[0] + ".cmod")
        bindings = (*dependency, "--module", f"web={work / f'web-{library}.cmod'}",
                    "--module", f"http_borrow_helper={helper}")
        ir = directory / "client.ll"
        (directory / "sources.txt").write_text("main.clyth\n")
        start = time.perf_counter()
        run(exe, "build", directory, *bindings, "-o", directory / "client", "--emit-llvm", ir)
        build_times[directory.name] = time.perf_counter() - start

        # Redirect only socket acquisitions and closes for a separate build.
        # The native operations still go through the SDK implementation.
        raw = ir.read_text()
        assert "call i32 @clyth_net_connect(" in raw and "call i32 @clyth_net_close(" in raw
        audited = directory / "audited.ll"
        audited.write_text(raw.replace("@clyth_net_connect(", "@clyth_http_test_connect(")
                              .replace("@clyth_net_close(", "@clyth_http_test_close("))
        published_modules = (h2, work / f"web-{library}.cmod", helper)
        objects = []
        for package in published_modules:
            obj = directory / (package.stem + ".o")
            obj.write_bytes(subprocess.check_output(["ar", "p", package, "unit.o"]))
            objects.append(obj)
        run(cc, "-Wno-override-module", "-Wl,--gc-sections", audited,
            lib / "platform.o", lib / "standard.o", *objects, audit, lib / "allocator.o",
            "-o", directory / "audited")

        if style != STYLE[0]:
            continue
        negative = {
            "consumed-socket": (f"""int32 main() {{
    TcpSocket socket=new TcpSocket();
    {alias}
    socket=new TcpSocket();
    if (secondName.open()) {{ return 1; }}
    return 0;
}}
""", "CLY2101"),
            "released-backing": ("""import h2wire
int32 main() {
    H2Buffer response=new H2Buffer();
    response.reserve(32);
    view<Vector<uint8>> raw=response.data();
    response=null;
    return cast<int32>(raw[0]);
}
""", "CLY2101"),
        }
        if caller == MODES[0]:
            negative["plain-socket"] = ("""int32 main() {
    TcpSocket socket=new TcpSocket();
    TcpSocket secondName=socket;
    if (secondName.open()) { return 1; }
    return 0;
}
""", "Copyable")
        else:
            # A new socket does not close a still-named original in share
            # mode. Both start closed and have independent cleanup slots.
            renewed, _ = negative.pop("consumed-socket")
            fixture = directory / "retained-socket.clyth"
            fixture.write_text(renewed)
            run(exe, "build", fixture, *bindings, "-o", directory / "retained-socket")
            run(directory / "retained-socket")
        for label, (program, diagnostic) in negative.items():
            fixture = directory / (label + ".clyth")
            fixture.write_text(program)
            failed = subprocess.run([exe, "build", fixture, *bindings, "-o", directory / label],
                                    cwd=work, env=env, capture_output=True, text=True)
            assert failed.returncode and diagnostic in failed.stderr, failed.stderr
            assert not (directory / label).exists()
            fixture.with_suffix(".txt").write_text(failed.stderr)
    write_json(work / "wire-client-build-seconds.json", build_times)


def verify_headers(run, exe, work, dependency, template):
    helpers = template.split("bool sendRequest(", 1)[0].replace("import http_borrow_helper\n", "")
    setup = """int32 main() {
    HttpRequest request=new HttpRequest();
    request.headerNames.push("x-branch");
    request.headerValues.push("base");
    view<HttpRequest> other=request;
    other.headerValues[0]="shared";
    if (request.header("x-branch")!="shared") { return 1; }
    HttpRequest independent=deriveRequest(other);
    independent.headerValues[0]="independent";
    if (other.header("x-branch")!="shared") { return 2; }
    request.headerValues[0]="original";
    if (other.header("x-branch")!="original" || independent.header("x-branch")!="independent") { return 3; }
    view<Vector<string>> oldHeaders=other.headerValues;
    view<Vector<string>> names=other.headerNames;
    request.body="unrelated";
    if (oldHeaders[0]!="original") { return 4; }
    Vector<string> replacement=new Vector<string>();
    replacement.push("replacement");
"""
    after_replacement = """
    if (request.header("x-branch")!="replacement" || other.header("x-branch")!="replacement" || names[0]!="x-branch" ||
        independent.header("x-branch")!="independent") { return 5; }
    return 0;
}
"""
    owner_replace = setup + "    request.headerValues=replacement;\n" + after_replacement
    stale_read = owner_replace.replace(
        after_replacement, "    if (oldHeaders[0]!=\"original\") { return 6; }\n" + after_replacement)
    alias_replace = owner_replace.replace("    request.headerValues=replacement;", "    other.headerValues=replacement;")
    dropped_owner = owner_replace.replace(
        after_replacement, "    request=null;\n    return other.headerCount()-1;\n}\n")
    expired = ("CLY2101", "View bound here", "Backing lifetime ended here")
    for caller, library in itertools.product(MODES, repeat=2):
        directory = work / ("headers-" + case_name(caller, library, "local"))
        bindings = (*dependency, "--module", f"web={work / f'web-{library}.cmod'}")
        cases = {
            "owner-replace": (owner_replace, ()),
            "stale-header-view": (stale_read, expired),
            "replace-through-view": (alias_replace, ("field replacement through a view",)),
            "dropped-owner": (dropped_owner, expired if caller == MODES[0] else ()),
        }
        plain = {
            "plain-" + name: (program.replace("view<HttpRequest> other=request;", "HttpRequest other=request;"), expected)
            for name, (program, expected) in cases.items()
        }
        if caller == MODES[0]:
            program, _ = plain["plain-owner-replace"]
            cases["plain-assignment"] = (program, ("CLY1401", "Copyable"))
            inferred = {
                "inferred-" + name: (
                    program.replace("view<HttpRequest> other=request;", "HttpRequest other=view request;"), expected
                )
                for name, (program, expected) in cases.items() if name != "plain-assignment"
            }
            cases.update(inferred)
            chain = inferred["inferred-owner-replace"][0].replace(
                "    return 0;\n}", """    HttpRequest forwarded=view other;
    other=null;
    if (forwarded.header("x-branch")!="replacement") { return 7; }
    return 0;
}""")
            cases["inferred-chain"] = (chain, ())
            cases["inferred-expired-chain"] = (
                chain.replace('    if (forwarded.header', '    request=null;\n    if (forwarded.header'), expired)
        else:
            cases.update(plain)
        for name, (program, expected) in cases.items():
            project = directory / name
            project.mkdir(parents=True, exist_ok=True)
            mode_manifest(project, caller)
            (project / "sources.txt").write_text("main.clyth\n")
            (project / "main.clyth").write_text(helpers + program)
            app = project / "app"
            app.unlink(missing_ok=True)
            built = run(exe, "build", project, *bindings, "-o", app,
                        check=False, capture_output=True, text=True)
            (project / "build.log").write_text(built.stdout + built.stderr)
            if expected:
                assert built.returncode and not app.exists(), (project, built)
                assert all(message in built.stderr for message in expected), (project, built.stderr)
            else:
                built.check_returncode()
                run(app, timeout=5)
    print("Verified HttpRequest headers and lifetimes with explicit views, inferred views, and plain share-mode bindings.")


# Same bodies are also compiled in the caller, to compare separate compilation.
JOIN_HELPERS = """void editUnrelated(view<HttpRequest> request) {
    if (request.body=="") { request.body="unrelated"; } else { request.body="edited twice"; }
}
exception HelperError { Stop }
void stopRequest(view<HttpRequest> request) {
    if (request.body=="") { raise HelperError.Stop("between owners"); }
    else { editUnrelated(request); }
}
void resetBuffer(view<H2Buffer> buffer) { buffer.reset(); }
"""


def verify_sharing(run, exe, cc, lib, work, dependency):
    helper = work / "http-borrow-helper.clyth"
    helper.write_text("import h2wire\nimport web\n" + JOIN_HELPERS + """
void editHeader(view<HttpRequest> request) { request.headerValues[0]="helper"; }
view<HttpRequest> inspectRequest(view<HttpRequest> request) {
    return request;
}
view<Vector<string>> inspectNames(view<HttpRequest> request) {
    return request.headerNames;
}
view<Vector<string>> inspectValues(view<HttpRequest> request) {
    return request.headerValues;
}
""")
    relay = work / "http-borrow-relay.clyth"
    relay.write_text("""import web
import http_borrow_helper
view<HttpRequest> relayRequest(view<HttpRequest> request) {
    editHeader(request);
    return inspectRequest(request);
}
""")
    setup = """    HttpRequest left=new HttpRequest();
    left.headerNames.push("x-branch");
    left.headerValues.push("left");
    HttpRequest middle=ALIAS left;
    HttpRequest tail=ALIAS middle;
    middle=null;
    if (tail.header("x-branch")!="left") { return 1; }
    middle=tail;
    HttpRequest right=new HttpRequest();
    right.headerNames.push("x-branch");
    right.headerValues.push("right");
    middle=right;
    middle.headerValues[0]="changed-right";
    tail.headerValues[0]="changed-left";
    if (right.header("x-branch")!="changed-right" || left.header("x-branch")!="changed-left") { return 2; }
"""
    module_flow = """    HttpRequest left=new HttpRequest();
    left.headerNames.push("x-branch");
    left.headerValues.push("left");
    HttpRequest shared=ALIAS left;
    view<HttpRequest> relayed=relayRequest(shared);
    if (left.header("x-branch")!="helper" || shared.header("x-branch")!="helper") { return 1; }
    view<Vector<string>> names=inspectNames(relayed);
    view<Vector<string>> values=inspectValues(relayed);
    if (values[0]!="helper" || names[0]!="x-branch") { return 2; }
    Vector<string> replacement=new Vector<string>();
    replacement.push("replacement");
    WRITE
    if (names[0]!="x-branch" || shared.header("x-branch")!="replacement" ||
        relayed.header("x-branch")!="replacement") { return 3; }
"""
    branch_flow = """exception HttpProbe { Stop }
int32 exercise(int32 mode) {
    HttpRequest request=new HttpRequest();
    request.headerNames.push("x-branch");
    request.headerValues.push("base");
    HttpRequest shared=ALIAS request;
    view<Vector<string>> values=shared.headerValues;
    Vector<string> replacement=new Vector<string>();
    replacement.push("replacement");
    if (mode==1) { return 0; }
    if (mode==2) { raise HttpProbe.Stop("test unwind"); }
    if (mode==0) { BRANCH } else { shared.headerValues[0]="other"; }
    int32 i=0;
    while (i<1) { LOOP i=i+1; }
    if (values[0]!="branch" || shared.header("x-branch")!="branch") { return 1; }
    return 0;
}
int32 main() {
    if (exercise(0)!=0 || exercise(3)!=0 || exercise(1)!=0) { return 1; }
    try { return exercise(2)+2; }
    catch (HttpProbe.Stop e) { if (e.message=="test unwind") { return 0; } }
    return 3;
}
"""
    wrapper = """struct Headers {
    view<Vector<string>> values;
    constructor(view<Vector<string>> values) { this.values=values; }
}
"""
    wrapped = """    HttpRequest request=new HttpRequest();
    request.headerValues.push("base");
    Headers owner=new Headers(request.headerValues);
    Headers alias=ALIAS owner;
    alias.values[0]="wrapper";
    if (request.headerValues[0]!="wrapper") { return 1; }
"""
    for library in MODES:
        web = work / f"web-{library}.cmod"
        bindings = (*dependency, "--module", f"web={web}")
        suffix = library.split("-")[0]
        helper_module = work / f"http-borrow-helper-{suffix}.cmod"
        relay_module = work / f"http-borrow-relay-{suffix}.cmod"
        run(exe, "build-module", helper, "--name", "http_borrow_helper", *bindings, "-o", helper_module)
        bindings += ("--module", f"http_borrow_helper={helper_module}")
        run(exe, "build-module", relay, "--name", "http_borrow_relay", *bindings, "-o", relay_module)
        bindings += ("--module", f"http_borrow_relay={relay_module}")
        for caller in MODES:
            directory = work / ("stress-" + case_name(caller, library, "local"))
            loop = "shared.headerValues[0]=\"branch\";"
            accepted = branch_flow.replace("BRANCH", loop).replace("LOOP", loop)
            cases = {
                "rebind": (setup + "    return 0;", ""),
                "drop-left": (setup + "    left=null;\n    if (tail.header(\"x-branch\")!=\"changed-left\") { return 4; } return 0;",
                              "CLY2101" if caller == MODES[0] else ""),
                "drop-right": (setup + "    right=null;\n    if (middle.header(\"x-branch\")!=\"changed-right\") { return 4; } return 0;",
                              "CLY2101" if caller == MODES[0] else ""),
                "drop-left-keep-right": (setup + '    left=null;\n    if (middle.header("x-branch")!="changed-right") { return 3; }\n    return 0;', ""),
                "drop-right-keep-left": (setup + '    right=null;\n    if (tail.header("x-branch")!="changed-left") { return 3; }\n    return 0;', ""),
                "replace-values": (module_flow.replace("WRITE", "left.headerValues=replacement;") + "    return 0;", ""),
                "stale-relayed-values": (module_flow.replace("WRITE", "left.headerValues=replacement;") +
                                          '    if (values[0]=="helper") { return 4; }\n    return 0;', "CLY2101"),
                "replace-through-helper-view": (module_flow.replace("WRITE", "relayed.headerValues=replacement;") +
                                                "    return 0;", "field replacement through a view"),
                "branches-cleanup": (accepted, ""),
                "branch-replaces-values": (accepted.replace(loop, "request.headerValues=replacement;", 1).replace(
                    'if (values[0]!="branch" || shared.header("x-branch")!="branch")',
                    'view<Vector<string>> joined=shared.headerValues;\n    if (joined[0]!="branch" || shared.header("x-branch")!="branch")'), ""),
                "loop-replaces-values": (accepted.replace(loop + " i=i+1;", "request.headerValues=replacement; i=i+1;"),
                                         "field replacement requires a local owner"),
                "wrapped-header": (wrapped + '    if (alias.values[0]!="wrapper") { return 2; }\n    return 0;', ""),
                "wrapped-stale-field": (wrapped + '    request=null;\n    if (alias.values[0]!="wrapper") { return 2; }\n    return 0;',
                                        "record contains an expired view"),
                "wrapped-stale-after-replace": (wrapped + '    request.headerValues=new Vector<string>();\n'
                                                '    if (alias.values[0]!="wrapper") { return 2; }\n    return 0;',
                                                "record contains an expired view"),
                "wrapped-owner-dropped": (wrapped + '    owner=null;\n    if (alias.values[0]!="wrapper") { return 2; }\n    return 0;',
                                          "CLY2101" if caller == MODES[0] else ""),
                "wrapped-extracted-view": (wrapped + '    view<Vector<string>> extracted=alias.values;\n    owner=null;\n'
                                           '    if (extracted[0]!="wrapper") { return 2; }\n    return 0;', ""),
                "wrapped-escape": (wrapper + "view<Vector<string>> escape() {\n" + wrapped.replace(
                    '    if (request.headerValues[0]!="wrapper") { return 1; }\n', "") +
                    "    return alias.values;\n}\nint32 main() { return 0; }\n", "returned view outlives local backing"),
            }
            # Only share mode extends the original request through a live alias.
            # Keep the projected values view live through the loop as well.
            drop = accepted.replace(loop, "request=null;", 1)
            for spelling, binding in (
                ("implicit", "HttpRequest shared=request;"),
                ("short", "HttpRequest shared=view request;"),
                ("full", "view<HttpRequest> shared=request;"),
            ):
                if caller == MODES[0] and spelling == "implicit":
                    continue
                cases["branch-drops-owner-" + spelling] = (
                    drop.replace("HttpRequest shared=ALIAS request;", binding),
                    "conditional owner release requires a terminal literal return" if caller == MODES[0] else "",
                )
            for name, (program, expected) in cases.items():
                project = directory / name
                project.mkdir(parents=True, exist_ok=True)
                mode_manifest(project, caller)
                (project / "sources.txt").write_text("main.clyth\n")
                if name.startswith("wrapped-") and name != "wrapped-escape":
                    program = wrapper + "int32 main() {\n" + program + "\n}\n"
                elif not name.startswith(("branch", "loop")) and name != "wrapped-escape":
                    program = "int32 main() {\n" + program + "\n}\n"
                program = program.replace("ALIAS ", "view " if caller == MODES[0] else "")
                (project / "main.clyth").write_text("import web\nimport http_borrow_relay\nimport http_borrow_helper\n" + program)
                app = project / "app"
                app.unlink(missing_ok=True)
                ir = project / "app.ll"
                build = run(exe, "build", project, *bindings, "-o", app, "--emit-llvm", ir,
                            check=False, capture_output=True, text=True)
                (project / "build.log").write_text(build.stdout + build.stderr)
                if expected:
                    assert build.returncode and not app.exists() and expected in build.stderr, (project, build)
                else:
                    build.check_returncode()
                    run(app, timeout=5)
                if name == "branches-cleanup" or (name.startswith("branch-drops-owner-") and not expected):
                    audit_request_cleanup(run, cc, lib, project, ir, (work / "h2wire.cmod", web, helper_module, relay_module))
    print("Verified chained and rebound requests, projected module views, control flow, and wrapped views in four caller/library combinations.")


def audit_request_cleanup(run, cc, lib, directory, ir, modules):
    raw = ir.read_text()
    exercise = re.search(r"^define[^\n]*@k\.result\.exercise\([^\n]*\n.*?^}", raw, re.M | re.S)
    assert exercise, directory
    drops = {"drop.web.HttpRequest", "drop.frame.web.HttpRequest"}
    drops.update(re.findall(r"^@(drop\.site[.\d]+) = .*ptr @drop(?:\.frame)?\.web\.HttpRequest$", raw, re.M))
    sites = "|".join(re.escape(symbol) for symbol in sorted(drops))
    counted, calls = re.subn(rf"(  call void @(?:{sites})\(ptr %\w+\)\n)",
                             r"\1  atomicrmw add ptr @http.request.drops, i32 1 monotonic\n", exercise[0])
    assert calls >= 3, (directory, calls)
    raw = raw[:exercise.start()] + counted + raw[exercise.end():]
    # Check after each exit, including the caught exception. The ordinary
    # test runs independently before adding the native audit.
    main = re.search(r"^define[^\n]*@k\.result\.main\([^\n]*\n.*?^}", raw, re.M | re.S)
    assert main, directory
    guarded, guards = re.subn(r"(^  %\w+ = call \{i32,i1\} @k\.result\.exercise\(i32 %\w+\)\n)",
                              r"\1  call void @http.check.drop()\n", main[0], flags=re.M)
    # A throwing call returns through an exception result, so the check
    # must run before the caller dispatches that result to its catch block.
    assert guards == 4, (directory, guards)
    raw = raw[:main.start()] + guarded + raw[main.end():]
    raw += """
@http.request.drops = internal global i32 0
define internal void @http.check.drop() {
  %count = atomicrmw xchg ptr @http.request.drops, i32 0 monotonic
  %once = icmp eq i32 %count, 1
  br i1 %once, label %ok, label %fail
ok:
  ret void
fail:
  call void @llvm.trap()
  unreachable
}
declare void @llvm.trap()
"""
    audited = directory / "audited.ll"
    audited.write_text(raw)
    objects = []
    for module in modules:
        obj = directory / (module.stem + ".o")
        obj.write_bytes(subprocess.check_output(["ar", "p", module, "unit.o"]))
        objects.append(obj)
    binary = directory / "audited"
    run(cc, "-Wno-override-module", "-Wl,--gc-sections", audited, lib / "platform.o",
        lib / "standard.o", *objects, lib / "allocator.o", "-o", binary)
    run(binary, timeout=5)


def verify_field_joins(run, exe, cc, lib, work, dependency):
    program = """import web
exception BuildError { Stop }
bool failFactory=false;
Vector<string> newValues() {
    Vector<string> result=new Vector<string>();
    result.push("new");
    if (failFactory) { raise BuildError.Stop("replacement interrupted"); }
    return result;
}
Vector<string> alternateValues() {
    Vector<string> result=new Vector<string>();
    result.push("other");
    return result;
}
int32 exercise(int32 mode) {
    HttpRequest request=new HttpRequest();
    request.headerNames.push("x-branch");
    request.headerValues.push("old");
    ALIAS
    view<Vector<string>> names=RECEIVER.headerNames;
    view<Vector<string>> old=RECEIVER.headerValues;
    if (mode!=0) { CHANGE } ELSE_ARM
    view<Vector<string>> fresh=RECEIVER.headerValues;
    if (names[0]!="x-branch") { return 1; }
    OLD_READ
    if (mode==0) { if (fresh[0]!=EXPECTED_FALSE) { return 2; } }
    else { if (fresh[0]!="new") { return 3; } }
    return 0;
}
int32 main() {
    if (exercise(0)!=0) { return 1; }
    if (exercise(1)!=0) { return 2; }
    failFactory=true;
    try { return exercise(2)+3; }
    catch (BuildError.Stop e) { if (e.message=="replacement interrupted") { return 0; } }
    return 4;
}
"""
    for caller, library in itertools.product(MODES, repeat=2):
        web = work / f"web-{library}.cmod"
        bindings = (*dependency, "--module", f"web={web}")
        directory = work / ("join-" + case_name(caller, library, "local"))
        alias = "view<HttpRequest> alias=request;" if caller == MODES[0] else "HttpRequest alias=request;"
        for spelling, declaration in (("borrowed", alias), ("unaliased", "")):
            setup = program.replace("ALIAS", declaration).replace("RECEIVER", "alias" if declaration else "request")
            replacement = setup.replace("CHANGE", "request.headerValues=newValues();")
            no_throw = setup.split("    failFactory=true;", 1)[0] + "    return 0;\n}\n"
            preserving = no_throw.replace("CHANGE", 'request.headerValues[0]="new";')
            local_copy = no_throw.replace("    if (mode!=0) { CHANGE } ELSE_ARM", """    Vector<string> replacement=new Vector<string>();
    replacement.push("new");
    if (mode!=0) { request.headerValues=replacement; } else {}""")
            preserve_else = 'else { request.body=old[0]; }'
            both = replacement.replace("ELSE_ARM", "else { request.headerValues=alternateValues(); }")
            early = replacement.replace("request.headerValues=newValues();", "request.headerValues=newValues(); return 0;")
            early_else = replacement.replace("ELSE_ARM", "else { return 0; }")
            cases = {
                "fresh": (replacement.replace("ELSE_ARM", preserve_else), False, False),
                "fresh-local-copy": (local_copy, False, False),
                "old-expired": (replacement.replace("ELSE_ARM", preserve_else), True, True),
                "old-preserved": (preserving.replace("ELSE_ARM", preserve_else), True, False),
                "both-replace": (both.replace("EXPECTED_FALSE", '"other"'), False, False),
                "both-expire": (both.replace("EXPECTED_FALSE", '"other"'), True, True),
                "early-replace": (early.replace("ELSE_ARM", preserve_else), True, False),
                "early-preserve": (early_else, False, False),
                "early-preserve-old-expires": (early_else, True, True),
                "fresh-then-dropped": (replacement.replace('    if (names[0]!="x-branch") { return 1; }', "    request=null;"),
                                       False, not declaration or caller == MODES[0]),
            }
            for name, (source, read_old, rejected) in cases.items():
                source = source.replace("ELSE_ARM", "").replace("EXPECTED_FALSE", '"old"')
                source = source.replace("OLD_READ", 'if (old[0]!=fresh[0]) { return 5; }' if read_old else "")
                project = directory / spelling / name
                project.mkdir(parents=True, exist_ok=True)
                mode_manifest(project, caller)
                (project / "sources.txt").write_text("main.clyth\n")
                (project / "main.clyth").write_text(source)
                app = project / "app"
                app.unlink(missing_ok=True)
                ir = project / "app.ll"
                built = run(exe, "build", project, *bindings, "-o", app, "--emit-llvm", ir,
                            check=False, capture_output=True, text=True)
                (project / "build.log").write_text(built.stdout + built.stderr)
                if rejected:
                    assert built.returncode and not app.exists() and "CLY2101" in built.stderr, (project, built)
                else:
                    built.check_returncode()
                    run(app, timeout=5)
                    if name in ("fresh", "both-replace", "early-replace", "early-preserve"):
                        audit_field_join(run, cc, lib, project, ir, (work / "h2wire.cmod", web),
                                         both=name == "both-replace")
    print("Verified fresh, expired, and preserved header views across the conditional field join.")


def audit_field_join(run, cc, lib, directory, ir, modules, both=False, loop_checks=()):
    raw = ir.read_text()

    def instrument(function, pattern, hook, count):
        nonlocal raw
        body = re.search(rf"^define[^\n]*@{re.escape(function)}\([^\n]*\n.*?^}}", raw, re.M | re.S)
        assert body, function
        updated, found = re.subn(pattern, hook, body[0], flags=re.M)
        assert found == count if count is not None else found > 0, (directory, function, found)
        raw = raw[:body.start()] + updated + raw[body.end():]

    def counter(name):
        return rf"\g<0>  atomicrmw add ptr @join.{name}, i32 1 monotonic\n"

    instrument("drop.web.HttpRequest",
               r"  %\w+ = getelementptr %T\.web\.HttpRequest, ptr %base, i32 0, i32 6\n"
               r"  %\w+ = load ptr, ptr %\w+\n  call void @text\.vector\.drop\(ptr (%\w+)\)\n"
               r"  call void @free\(ptr \1\)\n", counter("field"), 1)
    instrument("k.result.exercise", r"  call void @text\.vector\.drop\(ptr (%\w+)\)\n"
               r"  call void @free\(ptr \1\)\n", counter("replace"), 2 if both else 1)
    candidate = re.search(r"call ptr @f\.newValues\(ptr (%\w+)\)", raw)[1]
    instrument("k.result.exercise", rf"  call void @free\(ptr {re.escape(candidate)}\)\n",
               counter("candidate"), 1)
    instrument("f.newValues", r"  call void @text\.vector\.drop\(ptr %\w+\)\n", counter("factory"),
               None if loop_checks else 2)
    expected_checks = loop_checks or ((int(both), 0, 0), (1, 0, 0), (0, 1, 1))
    checks = iter(expected_checks)

    def check_call(match):
        replace, factory, candidate = next(checks)
        return match[0] + f"  call void @join.check(i32 {replace}, i32 {factory}, i32 {candidate})\n"

    instrument("k.result.main", r"^  %\w+ = call \{i32,i1\} @k\.result\.exercise\(i32 [^)\n]+\)\n",
               check_call, len(expected_checks))
    raw += """
@join.field = internal global i32 0
@join.replace = internal global i32 0
@join.factory = internal global i32 0
@join.candidate = internal global i32 0
define internal void @join.check(i32 %replace, i32 %factory, i32 %candidate) {
  %a = atomicrmw xchg ptr @join.field, i32 0 monotonic
  %b = atomicrmw xchg ptr @join.replace, i32 0 monotonic
  %c = atomicrmw xchg ptr @join.factory, i32 0 monotonic
  %d = atomicrmw xchg ptr @join.candidate, i32 0 monotonic
  %aok = icmp eq i32 %a, 1
  %bok = icmp eq i32 %b, %replace
  %cok = icmp eq i32 %c, %factory
  %dok = icmp eq i32 %d, %candidate
  %ab = and i1 %aok, %bok
  %cd = and i1 %cok, %dok
  %ok = and i1 %ab, %cd
  br i1 %ok, label %pass, label %fail
pass:
  ret void
fail:
  call void @llvm.trap()
  unreachable
}
declare void @llvm.trap()
"""
    audited = directory / "field-cleanup-audit.ll"
    audited.write_text(raw)
    objects = []
    for module in modules:
        obj = directory / (module.stem + ".o")
        obj.write_bytes(subprocess.check_output(["ar", "p", module, "unit.o"]))
        objects.append(obj)
    binary = directory / "field-cleanup-audit"
    run(cc, "-Wno-override-module", "-Wl,--gc-sections", audited, lib / "platform.o",
        lib / "standard.o", *objects, lib / "allocator.o", "-o", binary)
    run(binary, timeout=5)


def verify_field_loops(run, exe, cc, lib, work, dependency):
    program = """import web
exception BuildError { Stop }
int32 produced=0;
int32 failReplacementNumber=0;
Vector<string> newValues() {
    produced=produced+1;
    string value="three";
    if (produced==1) { value="one"; }
    if (produced==2) { value="two"; }
    Vector<string> result=new Vector<string>();
    result.push(value);
    if (produced==failReplacementNumber) { raise BuildError.Stop("replacement interrupted"); }
    return result;
}
int32 exercise(int32 count,int32 replaceBefore,int32 abortAt) {
    produced=0;
    failReplacementNumber=abortAt;
    HttpRequest request=new HttpRequest();
    request.headerNames.push("x-branch");
    request.headerValues.push("old");
    ALIAS
    view<Vector<string>> names=RECEIVER.headerNames;
    view<Vector<string>> old=RECEIVER.headerValues;
    int32 i=0;
    string seen="";
    while (i<count) {
        seen=RECEIVER.headerValues[0];
        if (i<replaceBefore) {
            request.headerValues=newValues();
            i=i+1;
            continue;
        }
        i=i+1;
    }
    view<Vector<string>> fresh=RECEIVER.headerValues;
    if (names[0]!="x-branch") { return 1; }
    CHECK
    return 0;
}
"""
    main = """int32 main() {
    if (exercise(0,0,0)!=0) { return 1; }
    if (exercise(1,1,0)!=0) { return 2; }
    if (exercise(3,3,0)!=0) { return 3; }
    if (exercise(4,3,0)!=0) { return 4; }
    try { return exercise(4,4,3)+5; }
    catch (BuildError.Stop e) { if (e.message=="replacement interrupted") { return 0; } }
    return 6;
}
"""
    fresh_check = """if (count==0 && (fresh[0]!="old" || seen!="")) { return 2; }
    if (count==1 && (fresh[0]!="one" || seen!="old")) { return 3; }
    if (count==3 && (fresh[0]!="three" || seen!="two")) { return 4; }
    if (count==4 && (fresh[0]!="three" || seen!="three")) { return 5; }"""
    old_check = 'if (old[0]!="old" || fresh[0]!="old") { return 6; }'
    preserving_main = "int32 main() { return exercise(3,0,0)+exercise(3,3,0); }\n"
    nested = program.replace("""        if (i<replaceBefore) {
            request.headerValues=newValues();
            i=i+1;
            continue;
        }
        i=i+1;""", """        if (i<3) {
            if (i<replaceBefore) {
                request.headerValues=newValues();
                i=i+1;
                continue;
            } else {
                i=i+1;
            }
        } else {
            break;
        }""")
    carried = nested.replace('    string seen="";', """    string seen="";
    Vector<string> seed=["seed"];
    view<Vector<string>> prior=seed;""").replace(
        "seen=RECEIVER.headerValues[0];", "seen=prior[0];").replace(
        "        }\n    }\n    view<Vector<string>> fresh", "        }\n        prior=request.headerNames;\n    }\n    view<Vector<string>> fresh")
    carried_main = "int32 main() { return exercise(4,1,0); }\n"
    carried_checks = 'if (seen!="x-branch" || prior[0]!="x-branch" || fresh[0]!="one") { return 7; }'
    cases = {
        "fresh": (program.replace("CHECK", fresh_check) + main, ""),
        "stale-after-loop": (program.replace("CHECK", old_check) + main, "CLY2101"),
        "stale-on-backedge": (program.replace("seen=RECEIVER.headerValues[0];", "seen=old[0];")
                              .replace("CHECK", fresh_check) + main, "CLY2101"),
        "statically-zero": (program.replace("while (i<count)", "while (false)").replace("CHECK", old_check)
                            + preserving_main, ""),
        "replacement-returns": (program.replace("i=i+1;\n            continue;", "return 0;")
                                .replace("CHECK", old_check) + preserving_main, ""),
        "statically-preserving": (program.replace("if (i<replaceBefore)", "if (false)").replace("CHECK", old_check)
                                  + preserving_main, ""),
        "nested-fresh": (nested.replace("CHECK", fresh_check) + main, ""),
        "nested-stale-after-loop": (nested.replace("CHECK", old_check) + main, "CLY2101"),
        "nested-stale-on-backedge": (nested.replace("seen=RECEIVER.headerValues[0];", "seen=old[0];")
                                     .replace("CHECK", fresh_check) + main, "CLY2101"),
        "nested-preserving": (nested.replace("if (i<replaceBefore)", "if (false)").replace("CHECK", old_check)
                               + "int32 main() { return exercise(4,4,0); }\n", ""),
        "loop-carried-view": (carried.replace("CHECK", carried_checks) + carried_main, ""),
        "loop-carried-replaced-view": (carried.replace("prior=request.headerNames;", "prior=request.headerValues;")
                                      .replace("CHECK", carried_checks) + carried_main,
                                      "loop-carried view may refer to replaced backing"),
    }
    for caller, library in itertools.product(MODES, repeat=2):
        directory = work / ("loop-" + case_name(caller, library, "local"))
        web = work / f"web-{library}.cmod"
        bindings = (*dependency, "--module", f"web={web}")
        spellings = {"unaliased": ""}
        if caller == MODES[0]:
            spellings.update(explicit="view<HttpRequest> alias=request;", inferred="HttpRequest alias=view request;")
        else:
            spellings["implicit"] = "HttpRequest alias=request;"
        for spelling, declaration in spellings.items():
            for name, (source, expected) in cases.items():
                project = directory / spelling / name
                project.mkdir(parents=True, exist_ok=True)
                mode_manifest(project, caller)
                (project / "sources.txt").write_text("main.clyth\n")
                source = source.replace("ALIAS", declaration).replace("RECEIVER", "alias" if declaration else "request")
                (project / "main.clyth").write_text(source)
                app = project / "app"
                app.unlink(missing_ok=True)
                ir = project / "app.ll"
                built = run(exe, "build", project, *bindings, "-o", app, "--emit-llvm", ir,
                            check=False, capture_output=True, text=True)
                (project / "build.log").write_text(built.stdout + built.stderr)
                if expected:
                    assert built.returncode and not app.exists() and expected in built.stderr, (project, built)
                else:
                    built.check_returncode()
                    run(app, timeout=5)
                    if name in ("fresh", "nested-fresh"):
                        audit_field_join(run, cc, lib, project, ir, (work / "h2wire.cmod", web),
                                         loop_checks=((0, 0, 0), (1, 0, 0), (3, 0, 0), (3, 0, 0), (2, 1, 1)))
    print("Verified loop-carried HttpRequest fields, preserved and stale views, and cleanup across continue and failure.")


def verify_numeric_loops(run, exe, work):
    fixture = """int32 drops=0;
struct Packet {
    Vector<int32> values;
    Vector<int32> tags;
    void on_free() { drops=drops+1; }
}
int32 inspect(int32 count) {
    Packet owner=new Packet();
    owner.values.push(11);
    owner.tags.push(6);
    ALIAS
    view<Vector<int32>> old=alias.values;
    Vector<int32> initial=[-3];
    Vector<int32> replacement=[42];
    view<Vector<int32>> carried=initial;
    int32 i=0;
    int32 previous=0;
    while (i<count) {
        previous=carried[0];
        if (i<3) {
            if (i==0) {
                owner.values=replacement;
                i=i+1;
                continue;
            } else {
                i=i+1;
            }
        } else {
            break;
        }
        carried=owner.tags;
    }
    view<Vector<int32>> fresh=alias.values;
    if (previous!=6 || fresh[0]!=42 || carried[0]!=6) { return 1; }
    return 0;
}
int32 main() { if (inspect(4)!=0 || drops!=1) { return 1; } return 0; }
"""
    for mode in MODES:
        alias = "Packet alias=view owner;" if mode == MODES[0] else "Packet alias=owner;"
        program = "module-semantics: " + mode + "\n" + fixture.replace("ALIAS", alias)
        cases = {
            "nested-carried-view": (program, ""),
            "stale-pre-loop": (program.replace("previous!=6", "old[0]!=11"), "CLY2101"),
            "stale-carried-view": (program.replace("carried=owner.tags;", "carried=owner.values;"),
                                  "loop-carried view may refer to replaced backing"),
        }
        for name, (source, expected) in cases.items():
            project = work / "numeric-loops" / mode / name
            project.mkdir(parents=True, exist_ok=True)
            main = project / "main.clyth"
            main.write_text(source)
            app = project / "app"
            app.unlink(missing_ok=True)
            built = run(exe, "build", main, "-o", app, check=False, capture_output=True, text=True)
            (project / "build.log").write_text(built.stdout + built.stderr)
            if expected:
                assert built.returncode and not app.exists() and expected in built.stderr, (project, built)
            else:
                built.check_returncode()
                run(app, timeout=5)
    print("Verified the same nested joins and carried-view proof on Vector<int32>.")


def verify_owner_joins(run, exe, cc, lib, work, dependency):
    fixture = """import web
exception OwnerError { Stop }
int32 failReplacementNumber=0;
int32 made=0;
HttpRequest replacement() {
    HttpRequest result=new HttpRequest();
    made=made+1;
    string value="three";
    if (made==1) { value="one"; }
    if (made==2) { value="two"; }
    result.headerNames.push("x");
    result.headerValues.push(value);
    if (made==failReplacementNumber) { raise OwnerError.Stop("replacement failed"); }
    return result;
}
HttpRequest alternate() {
    HttpRequest result=new HttpRequest();
    result.headerNames.push("x");
    result.headerValues.push("other");
    return result;
}
int32 exercise(int32 count,int32 abortAt) {
    made=0;
    failReplacementNumber=abortAt;
    HttpRequest request=new HttpRequest();
    request.headerNames.push("x");
    request.headerValues.push("old");
    OLD_ALIAS
    CHANGE
    FRESH_ALIAS
    CHECK
    return 0;
}
"""
    branch_main = """int32 main() {
    if (exercise(0,0)!=0 || exercise(1,0)!=0) { return 1; }
    try { return exercise(1,1)+3; }
    catch (OwnerError.Stop e) { if (e.message=="replacement failed") { return 0; } }
    return 4;
}
"""
    loop_main = """int32 main() {
    if (exercise(0,0)!=0 || exercise(1,0)!=0 || exercise(3,0)!=0 || exercise(4,0)!=0) { return 1; }
    try { return exercise(4,3)+3; }
    catch (OwnerError.Stop e) { if (e.message=="replacement failed") { return 0; } }
    return 4;
}
"""
    break_main = """int32 main() {
    if (exercise(0,0)!=0 || exercise(3,0)!=0) { return 1; }
    try { return exercise(3,1)+3; }
    catch (OwnerError.Stop e) { if (e.message=="replacement failed") { return 0; } }
    return 4;
}
"""
    loop = """int32 i=0;
    string seen="";
    while (i<count) {
        LOOP_ALIAS
        seen=CURRENT.headerValues[0];
        if (i<3) {
            request=replacement();
            i=i+1;
            continue;
        } else {
            break;
        }
    }"""
    check = """if (count==0 && FRESH.header("x")!="old") { return 1; }
    if (count==1 && FRESH.header("x")!="one") { return 2; }"""
    check_loop = check + """
    if (count==1 && seen!="old") { return 5; }
    if (count==3 && (seen!="two" || FRESH.header("x")!="three")) { return 6; }
    if (count==4 && (seen!="three" || FRESH.header("x")!="three")) { return 7; }"""
    break_loop = """int32 i=0;
    string seen="";
    while (i<count) {
        seen=PREVIOUS.headerValues[0];
        if (i==2) { request=replacement(); break; }
        i=i+1;
    }"""
    break_check = """if (count==0 && FRESH.header("x")!="old") { return 1; }
    if (count==3 && (FRESH.header("x")!="one" || seen!="old")) { return 2; }"""
    one_arm = "if (count!=0) { request=replacement(); } else { request.body=\"kept\"; }"
    both_arms = "if (count!=0) { request=replacement(); } else { request=alternate(); }"
    early_arm = "if (count!=0) { request=replacement(); return 0; } else { request.body=\"kept\"; }"
    for caller, library in itertools.product(MODES, repeat=2):
        web = work / f"web-{library}.cmod"
        bindings = (*dependency, "--module", f"web={web}")
        explicit = "view<HttpRequest> NAME=request;"
        implicit = "HttpRequest NAME=request;"
        spelling = explicit if caller == MODES[0] else implicit
        for names, declaration in (("borrowed", spelling), ("unaliased", "")):
            directory = work / ("owner-" + case_name(caller, library, "local")) / names
            expired = 'if (OLD.header("x")!="old") { return 8; }'
            cases = {
                "branch-join": (one_arm, check, branch_main, "", ((1, 0), (2, 0), (1, 1))),
                "both-branches": (both_arms, check.replace('"old"', '"other"'), branch_main, "", ((2, 0), (2, 0), (1, 1))),
                "early-return": (early_arm, expired, branch_main, "", ((1, 0), (2, 0), (1, 1))),
                "loop": (loop, check_loop, loop_main, "", ((1, 0), (2, 0), (4, 0), (4, 0), (3, 1))),
                "replacement-on-break": (break_loop, break_check, break_main, "", ((1, 0), (2, 0), (1, 1))),
                "statically-preserved": (one_arm.replace("count!=0", "false"), expired,
                                         "int32 main() { return exercise(1,0); }\n", "", ()),
                "stale-projected": ('view<Vector<string>> oldField=request.headerValues;\n    ' + one_arm,
                                    'if (oldField[0]!="old") { return 9; }', branch_main, "CLY2101", ()),
            }
            if declaration:
                cases.update({
                    # A whole-object alias can retain the old request in a sharing
                    # project. Verify the new binding too, and count both drops.
                    "prior-branch": (one_arm, expired + "\n    " + check, branch_main,
                                     "CLY2101" if caller == MODES[0] else "", ((1, 0), (2, 0), (1, 1))),
                    "stale-after-loop": (loop, expired, loop_main, "CLY2101", ()),
                    "stale-after-break": (break_loop, expired, break_main, "CLY2101", ()),
                    "stale-inside-loop": (loop.replace("LOOP_ALIAS\n        seen=CURRENT.headerValues[0];", "seen=old.headerValues[0];"),
                                          check_loop, loop_main, "CLY2101", ()),
                })
            for name, (change, test, main, expected, counts) in cases.items():
                project = directory / name
                project.mkdir(parents=True, exist_ok=True)
                mode_manifest(project, caller)
                (project / "sources.txt").write_text("main.clyth\n")
                source = fixture.replace("OLD_ALIAS", declaration.replace("NAME", "old")).replace(
                    "FRESH_ALIAS", declaration.replace("NAME", "fresh")).replace("CHANGE", change)
                source = source.replace("CHECK", test).replace("FRESH", "fresh" if declaration else "request").replace(
                    "OLD", "old" if declaration else "request")
                source = source.replace("LOOP_ALIAS", declaration.replace("NAME", "iteration")).replace(
                    "CURRENT", "iteration" if declaration else "request")
                source = source.replace("PREVIOUS", "old" if declaration else "request")
                (project / "main.clyth").write_text(source + main)
                app = project / "app"
                app.unlink(missing_ok=True)
                ir = project / "app.ll"
                result = run(exe, "build", project, *bindings, "-o", app, "--emit-llvm", ir,
                             check=False, capture_output=True, text=True)
                (project / "build.log").write_text(result.stdout + result.stderr)
                if expected:
                    assert result.returncode and not app.exists() and expected in result.stderr, (project, result)
                else:
                    result.check_returncode()
                    run(app, timeout=5)
                    if counts:
                        audit_owner_joins(run, cc, lib, project, ir, (work / "h2wire.cmod", web), counts)
    print("Verified whole-owner HttpRequest joins, loops, retained aliases, expired views and replacement cleanup.")


def audit_owner_joins(run, cc, lib, directory, ir, modules, counts, resources=(
    ("k.result.exercise", "web.HttpRequest"),
    ("f.replacement", "web.HttpRequest"),
)):
    raw = ir.read_text()

    def instrument(function, pattern, hook):
        nonlocal raw
        body = re.search(rf"^define[^\n]*@{re.escape(function)}\([^\n]*\n.*?^}}", raw, re.M | re.S)
        assert body, function
        updated, found = re.subn(pattern, hook, body[0], flags=re.M)
        assert found, (directory, function)
        raw = raw[:body.start()] + updated + raw[body.end():]
        return found

    for counter, (function, record) in enumerate(resources):
        drop = {f"drop.{record}", f"drop.frame.{record}"}
        drop.update(re.findall(rf"^@(drop\.site[.\d]+) = .*ptr @drop(?:\.frame)?\.{re.escape(record)}$", raw, re.M))
        names = "|".join(re.escape(symbol) for symbol in sorted(drop))
        instrument(function, rf"^  call void @(?:{names})\(ptr %\w+\)\n",
                   rf"\g<0>  atomicrmw add ptr @owner.{counter}, i32 1 monotonic\n")
    expected = iter(counts)

    def check(match):
        values = ", ".join(f"i32 {value}" for value in next(expected))
        return match[0] + f"  call void @owner.check({values})\n"

    assert instrument("k.result.main", r"^  %\w+ = call \{i32,i1\} @k\.result\.exercise\(i32 [^)\n]+\)\n",
                      check) == len(counts)
    slots = range(len(resources))
    raw += "".join(f"\n@owner.{i} = internal global i32 0" for i in slots)
    raw += "\ndefine internal void @owner.check(" + ", ".join(f"i32 %expected{i}" for i in slots) + ") {\n"
    previous = "true"
    for i in slots:
        raw += (f"  %count{i} = atomicrmw xchg ptr @owner.{i}, i32 0 monotonic\n"
                f"  %match{i} = icmp eq i32 %count{i}, %expected{i}\n"
                f"  %ok{i} = and i1 {previous}, %match{i}\n")
        previous = f"%ok{i}"
    raw += f"  br i1 {previous}, label %pass, label %fail\n"
    raw += """
pass:
  ret void
fail:
  call void @llvm.trap()
  unreachable
}
declare void @llvm.trap()
"""
    audited = directory / "owner-cleanup-audit.ll"
    audited.write_text(raw)
    objects = []
    for module in modules:
        obj = directory / (module.stem + ".o")
        obj.write_bytes(subprocess.check_output(["ar", "p", module, "unit.o"]))
        objects.append(obj)
    binary = directory / "owner-cleanup-audit"
    run(cc, "-Wno-override-module", "-Wl,--gc-sections", audited, lib / "platform.o",
        lib / "standard.o", *objects, lib / "allocator.o", "-o", binary)
    run(binary, timeout=5)


def verify_h2buffer_rebinding(run, exe, work, bindings):
    program = """import h2wire
int32 generation=0;
H2Buffer nextBuffer() {
    H2Buffer result=new H2Buffer();
    generation=generation+1;
    result.initialCapacity=generation;
    result.reserve(generation);
    return result;
}
int32 process(int32 count) {
    generation=0;
    H2Buffer buffer=new H2Buffer();
    buffer.initialCapacity=11;
    buffer.reserve(11);
    ALIAS
    int32 turns=0;
    while (turns<count) {
        if (turns<3) {
            buffer=nextBuffer();
            turns=turns+1;
            continue;
        } else { break; }
    }
    FRESH
    if (count==0 && current.initialCapacity!=11) { return 1; }
    if (count==4 && current.initialCapacity!=3) { return 2; }
    return 0;
}
int32 main() { if (process(0)!=0 || process(4)!=0) { return 1; } return 0; }
"""
    for mode in MODES:
        alias = "H2Buffer NAME=view buffer;" if mode == MODES[0] else "H2Buffer NAME=buffer;"
        source = "module-semantics: " + mode + "\n" + program.replace("ALIAS", alias.replace("NAME", "old"))
        source = source.replace("FRESH", alias.replace("NAME", "current"))
        folder = work / "h2buffer-owner" / mode
        folder.mkdir(parents=True, exist_ok=True)
        path = folder / "main.clyth"
        path.write_text(source)
        app = folder / "app"
        run(exe, "build", path, *bindings, "-o", app)
        run(app, timeout=5)
        stale = folder / "stale.clyth"
        stale.write_text(source.replace("current.initialCapacity", "old.initialCapacity"))
        result = run(exe, "build", stale, *bindings, "-o", folder / "invalid", check=False, capture_output=True, text=True)
        (folder / "stale.log").write_text(result.stderr)
        assert result.returncode and "CLY2101" in result.stderr, result
    print("Verified whole-owner loop rebinding on the H2Buffer package type.")


def verify_composed_ownership(run, exe, cc, lib, work, dependency):
    fixture = """import web
import h2wire
import http_borrow_helper
import http_borrow_relay
exception WorkflowError { Stop }
bool failBuffer=false;
struct SavedHeaders {
    view<Vector<string>> data;
    constructor(view<Vector<string>> input) { this.data=input; }
}
HttpRequest initialRequest() {
    HttpRequest result=new HttpRequest();
    result.headerNames.push("x");
    result.headerValues.push("original");
    return result;
}
HttpRequest nextRequest() {
    HttpRequest result=new HttpRequest();
    result.headerNames.push("x");
    result.headerValues.push("next");
    return result;
}
H2Buffer nextBuffer() {
    H2Buffer result=new H2Buffer();
    result.initialCapacity=47;
    result.reserve(47);
    if (failBuffer) { raise WorkflowError.Stop("buffer replacement failed"); }
    return result;
}
int32 exercise(int32 mode) {
    HttpRequest request=initialRequest();
    H2Buffer buffer=new H2Buffer();
    buffer.initialCapacity=11;
    buffer.reserve(11);
    BEFORE_REQUEST
    BEFORE_BUFFER
    EXPECT
    failBuffer=mode==2;
    if (mode!=0) { BOTH } else { ELSE }
    CURRENT_REQUEST
    CURRENT_BUFFER
    if (REQUEST.header("x")!=expectedRequest || BUFFER.initialCapacity!=expectedBuffer) { return 1; }
    view<Vector<string>> names=inspectNames(REQUEST);
    view<Vector<string>> values=inspectValues(REQUEST);
    SavedHeaders kept=new SavedHeaders(names);
    SavedHeaders changed=new SavedHeaders(values);
    Vector<string> replacement=["edited"];
    FIELD_WRITE
    view<Vector<string>> newValues=inspectValues(REQUEST);
    if (kept.data[0]!="x" || names[0]!="x" || newValues[0]!=EXPECTED_VALUES) { return 2; }
    PROBE
    view<vector<uint8>> bytes=BUFFER.data();
    int32 i=0;
    while (i<3) {
        view<HttpRequest> returned=relayRequest(REQUEST);
        bytes[0]=cast<uint8>(i);
        if (returned.header("x")!="helper" || kept.data[0]!="x") { return 3; }
        i=i+1;
    }
    if (bytes[0]!=cast<uint8>(2) || newValues[0]!="helper") { return 4; }
    return 0;
}
"""
    combined_main = """int32 main() {
    if (exercise(0)!=0 || exercise(1)!=0) { return 1; }
    try { return exercise(2)+2; }
    catch (WorkflowError.Stop e) { if (e.message=="buffer replacement failed") { return 0; } }
    return 3;
}
"""
    simple_main = "int32 main() { if (exercise(0)!=0 || exercise(1)!=0) { return 1; } return 0; }\n"
    field_only = fixture.replace("BOTH", "request=nextRequest();").replace("ELSE", "request.body=\"kept\";")
    owner_only = fixture.replace("BOTH", "request=nextRequest(); buffer=nextBuffer();").replace("ELSE", "request=nextRequest();")
    composed = owner_only.replace("FIELD_WRITE", "request.headerValues=replacement;")
    cases = {
        "field-only": (field_only.replace("FIELD_WRITE", "request.headerValues=replacement;"), simple_main, "", ""),
        "owners-only": (owner_only.replace("FIELD_WRITE", ""), combined_main, "", ""),
        "combined": (composed, combined_main, "", ""),
        "stale-request": (composed, combined_main, 'if (priorRequest.header("x")!="original") { return 5; }', "CLY2101"),
        "stale-buffer": (composed, combined_main, "if (priorBuffer.initialCapacity!=11) { return 6; }", "CLY2101"),
        "stale-values": (composed, combined_main, 'if (values[0]!="next") { return 7; }', "CLY2101"),
        "stale-wrapped-values": (composed, combined_main, 'if (changed.data[0]!="next") { return 8; }',
                                 "record contains an expired view"),
        "preserved-buffer": (field_only.replace("FIELD_WRITE", "request.headerValues=replacement;"), simple_main,
                             "if (priorBuffer.initialCapacity!=11) { return 9; }", ""),
        "preserved-buffer-on-continuing-path": (
            composed.replace("buffer=nextBuffer();", "buffer=nextBuffer(); return 0;"), combined_main,
            "if (priorBuffer.initialCapacity!=11) { return 9; }", ""),
        "helper-inside-join": (
            composed.replace("request=nextRequest(); buffer=nextBuffer();",
                             "request=nextRequest(); relayRequest(request); buffer=nextBuffer();"),
            combined_main, "", ""),
        "helper-after-join": (
            composed.replace(
                "    request.headerValues=replacement;",
                "    if (mode!=0) { relayRequest(REQUEST); }\n    request.headerValues=replacement;"),
            combined_main, "", ""),
    }
    middle = "request=nextRequest(); buffer=nextBuffer();"

    # The two guards read the same local. Only the preserving arm may use the
    # original request. The post-join borrow always refers to the current one.
    guarded = composed.replace(
        "if (mode!=0) { " + middle + " } else { request=nextRequest(); }",
        "bool change=mode!=0; if (change) { request=nextRequest(); editUnrelated(request); buffer=nextBuffer(); } "
        "if (!change) { editUnrelated(ORIGINAL); }")
    assert guarded != composed
    alias_use = """Vector<string> sharedValues=BORROW newValues;
    Vector<string> snapshot=sharedValues.deepCopy();
    sharedValues[0]="shared";
    if (REQUEST.header("x")!="shared" || snapshot[0]!="edited") { return 17; }
    editUnrelated(REQUEST);
    if (REQUEST.body!="edited twice") { return 18; }"""
    cases["shared-workflow"] = (guarded, combined_main, alias_use, "")
    cases["shared-workflow-expired"] = (
        guarded.replace("    request.headerValues=replacement;",
                        "    Vector<string> old=BORROW values; request.headerValues=replacement;"),
        combined_main, 'if (old[0]=="original") { return 19; }', "CLY2101")

    def with_call(body, call):
        return body.replace(middle, f"request=nextRequest(); {call} buffer=nextBuffer();")

    for locality in ("local", "imported"):
        # Keep the local definitions distinct from the imported declarations.
        local_source = JOIN_HELPERS + """
view<HttpRequest> inspectLocal(view<HttpRequest> request) {
    return request;
}
"""
        local_source = local_source.replace("HelperError", "LocalHelperError")
        for fn in ("stopRequest", "editUnrelated", "resetBuffer"):
            local_source = local_source.replace(fn, fn + "Local")
        src = composed.replace("bool failBuffer", local_source + "bool failBuffer") if locality == "local" else composed
        suffix = "Local" if locality == "local" else ""
        read = "inspectLocal" if locality == "local" else "inspectRequest"
        cases[f"{locality}-read"] = (with_call(src, f"{read}(request);"), combined_main, "", "")
        cases[f"{locality}-edit"] = (
            with_call(src, f"editUnrelated{suffix}(request);"), combined_main,
            'if (mode==1 && REQUEST.body!="unrelated") { return 10; }', "")
        error_type = "LocalHelperError" if suffix else "HelperError"
        throwing_main = f"""int32 main() {{
    if (exercise(0)!=0) {{ return 1; }}
    try {{ return exercise(1)+2; }}
    catch ({error_type}.Stop e) {{ if (e.message=="between owners") {{ return 0; }} }}
    return 3;
}}
"""
        cases[f"{locality}-throw"] = (with_call(src, f"stopRequest{suffix}(request);"), throwing_main, "", "")
        # reset swaps out the buffer's storage. It cannot receive the preservation
        # certificate. The no-join control proves the helper itself is well typed.
        reset = f"resetBuffer{suffix}(buffer);"
        reset_control = src.replace("    BEFORE_REQUEST", f"""    view<vector<uint8>> descriptor=buffer.data();
    if (descriptor.size()<11) {{ return 11; }}
    {reset}
    if (descriptor.size()!=0) {{ return 12; }}
    buffer.reserve(11);
    BEFORE_REQUEST""")
        cases[f"{locality}-reset-control"] = (reset_control, combined_main, "", "")
        cases[f"{locality}-reset-in-join"] = (with_call(src, reset), combined_main, "", "cannot prove this call preserves borrowed storage")
        cases[f"{locality}-old-binding"] = (with_call(src, f"{read}(request);"), combined_main,
                                            'if (priorRequest.header("x")!="original") { return 6; }', "CLY2101")
        before = src.replace("    BEFORE_REQUEST", """    view<Vector<string>> previous=inspectValues(request);
    BEFORE_REQUEST""")
        cases[f"{locality}-old-projection"] = (with_call(before, f"{read}(request);"), combined_main,
                                               'if (previous[0]=="original") { return 6; }', "CLY2101")
        # The fresh aliases have different owners. The header descriptor of a
        # third, continuously live request must survive an unrelated field edit.
        live = src.replace("    BEFORE_REQUEST", """    HttpRequest peer=initialRequest();
    view<Vector<string>> previous=inspectValues(peer);
    BEFORE_REQUEST""")
        cases[f"{locality}-preserved-projection"] = (
            with_call(live, f"editUnrelated{suffix}(peer);"), combined_main,
            'if (previous[0]!="original" || (mode==1 && peer.body!="unrelated")) { return 6; }', "")
    # A whole-object alias can keep the old object alive in sharing mode.
    # The later field write must follow the current receiver. Keep a control
    # without that write to distinguish retention from field invalidation.
    prior_cases = ("stale-request", "stale-buffer", "local-old-binding", "imported-old-binding")
    for label in prior_cases:
        body, main, probe, diagnostic = cases[label]
        assert body.count("request.headerValues=replacement;") == 1
        cases[label + "-without-field-write"] = (
            body.replace("request.headerValues=replacement;", ""), main, probe, diagnostic)
    for caller, library in itertools.product(MODES, repeat=2):
        suffix=library.split("-")[0]
        web = work / f"web-{library}.cmod"
        helper = work / f"http-borrow-helper-{suffix}.cmod"
        relay = work / f"http-borrow-relay-{suffix}.cmod"
        modules = (work / "h2wire.cmod", web, helper, relay)
        bindings = (*dependency, "--module", f"web={web}", "--module", f"http_borrow_helper={helper}",
                    "--module", f"http_borrow_relay={relay}")
        for spelling in ("borrowed", "unaliased"):
            borrowing = spelling == "borrowed"

            def alias(record, local, owner):
                if not borrowing:
                    return ""
                operator = "view " if caller == MODES[0] else ""
                return f"{record} {local}={operator}{owner};"

            for name, (source, main, probe, diagnostic) in cases.items():
                if caller == MODES[1] and (name in prior_cases or name.endswith("-without-field-write")):
                    diagnostic = ""
                if not borrowing and (probe.startswith("if (prior")):
                    continue
                directory = work / ("composed-" + case_name(caller, library, "local")) / spelling / name
                directory.mkdir(parents=True, exist_ok=True)
                mode_manifest(directory, caller)
                (directory / "sources.txt").write_text("main.clyth\n")
                if main == simple_main:
                    expect = ('string expectedRequest="next"; int32 expectedBuffer=11;\n'
                              '    if (mode==0) { expectedRequest="original"; }')
                else:
                    expect = ('string expectedRequest="next"; int32 expectedBuffer=47;\n'
                              '    if (mode==0) { expectedBuffer=11; }')
                if name.startswith("shared-workflow"):
                    expect += '\n    if (mode==0) { expectedRequest="original"; }'
                if name == "helper-inside-join":
                    expect += '\n    if (mode!=0) { expectedRequest="helper"; }'
                source = (source.replace("PROBE", probe).replace("BEFORE_REQUEST", alias("HttpRequest", "priorRequest", "request"))
                          .replace("BEFORE_BUFFER", alias("H2Buffer", "priorBuffer", "buffer"))
                          .replace("CURRENT_REQUEST", alias("HttpRequest", "currentRequest", "request"))
                          .replace("CURRENT_BUFFER", alias("H2Buffer", "currentBuffer", "buffer"))
                          .replace("EXPECTED_VALUES", '"next"' if name == "owners-only" or name.endswith("-without-field-write") else '"edited"')
                          .replace("EXPECT", expect)
                          .replace("BORROW", "view " if caller == MODES[0] else "")
                          .replace("ORIGINAL", "priorRequest" if borrowing else "request")
                          .replace("REQUEST", "currentRequest" if borrowing else "request")
                          .replace("BUFFER", "currentBuffer" if borrowing else "buffer"))
                (directory / "main.clyth").write_text(source + main)
                app = directory / "app"
                app.unlink(missing_ok=True)
                ir = directory / "app.ll"
                built = run(exe, "build", directory, *bindings, "-o", app, "--emit-llvm", ir,
                            check=False, capture_output=True, text=True)
                (directory / "build.log").write_text(built.stdout + built.stderr)
                if diagnostic:
                    assert built.returncode and not app.exists() and diagnostic in built.stderr, (directory, built)
                else:
                    built.check_returncode()
                    run(app, timeout=5)
                    if name.endswith("-throw"):
                        audit_owner_joins(run, cc, lib, directory, ir, modules, ((2, 1), (2, 1)),
                                          (("k.result.exercise", "web.HttpRequest"), ("k.result.exercise", "h2wire.H2Buffer")))
                    if name in ("combined", "shared-workflow"):
                        counters = (("k.result.exercise", "web.HttpRequest"),
                                    ("k.result.exercise", "h2wire.H2Buffer"),
                                    ("f.nextBuffer", "h2wire.H2Buffer"))
                        audit_owner_joins(run, cc, lib, directory, ir, modules,
                                          ((1 if name == "shared-workflow" else 2, 1, 0), (2, 2, 0), (2, 1, 1)), counters)
    print("Verified composed request/buffer ownership, imported views, wrapper expiry, and partial-failure cleanup.")

    verify_join_codegen(work)
    verify_changed_helper(run, exe, work, dependency)


def verify_changed_helper(run, exe, work, dependency):
    """The same helper name and return-origin annotation can have different effects."""
    directory = work / "changed-helper"
    directory.mkdir(exist_ok=True)
    library = work / f"web-{MODES[0]}.cmod"
    bindings = (*dependency, "--module", f"web={library}")
    original = (work / "http-borrow-helper.clyth").read_text()
    changed = original.replace('request.headerValues[0]="helper";',
                               'if (request.body=="") { request.headerValues[0]="helper"; } '
                               'else { request.headerValues.resize(0); }')
    assert changed != original
    source = directory / "helper.clyth"
    source.write_text(changed)
    helper = directory / "helper.cmod"
    run(exe, "build-module", source, "--name", "http_borrow_helper", *bindings, "-o", helper)
    bindings += ("--module", f"http_borrow_helper={helper}")
    app = work / ("composed-" + case_name(MODES[1], MODES[0], "local")) / "borrowed/helper-inside-join"
    relay = directory / "relay.cmod"
    old = work / "http-borrow-relay-copy.cmod"
    for use, expected in ((old, "Missing or mismatched dependency"), (relay, "cannot prove this call preserves")):
        if use == relay:
            run(exe, "build-module", work / "http-borrow-relay.clyth", "--name", "http_borrow_relay",
                *bindings, "-o", relay)
        output = directory / "app"
        output.unlink(missing_ok=True)
        result = run(exe, "build", app, *bindings, "--module", f"http_borrow_relay={use}", "-o", output,
                     check=False, capture_output=True, text=True)
        (directory / (use.stem + ".log")).write_text(result.stdout + result.stderr)
        assert result.returncode and expected in result.stderr and not output.exists(), (directory, result)


def verify_join_codegen(work):
    """Compare executed code and the complete call inventory of the audited function."""
    from collections import Counter
    from hashlib import sha256

    evidence = {}
    for case in ("helper-inside-join", "local-throw", "imported-throw", "shared-workflow"):
        sections = []
        calls = []
        for mode, spelling in ((MODES[0], "borrowed"), (MODES[1], "borrowed"), (MODES[0], "unaliased")):
            directory = work / ("composed-" + case_name(mode, MODES[0], "local")) / spelling / case
            code = subprocess.check_output(["objcopy", "-O", "binary", "--only-section=.text",
                                            directory / "app", "/dev/stdout"])
            assert code, directory
            sections.append(sha256(code).hexdigest())
            ir = (directory / "app.ll").read_text()
            function = re.search(r"^define[^\n]*@k\.result\.exercise\([^\n]*\n.*?^}", ir, re.M | re.S)
            assert function, directory
            targets = re.findall(r"\bcall [^\n]*?@([\w.$]+)\(", function[0])
            calls.append(Counter(re.sub(r"\.site(?:\.\d+)+$", ".site", name) for name in targets))
        assert sections[0] == sections[1], (case, sections)
        assert calls[0] and calls[0] == calls[1] == calls[2], (case, calls)
        evidence[case] = {"explicitViewText": sections[0], "implicitShareText": sections[1],
                          "unaliasedText": sections[2], "exerciseCalls": dict(sorted(calls[0].items()))}
    write_json(work / "join-codegen.json", evidence)


class RecordingServer(HTTPServer):
    def __init__(self):
        self.connections = 0
        self.requests = []
        self.errors = []
        super().__init__(("127.0.0.1", 0), Request)

    def get_request(self):
        connection, address = super().get_request()
        connection.settimeout(5)
        self.connections += 1
        return connection, address

    def handle_error(self, request, client_address):
        import traceback
        self.errors.append(traceback.format_exc())


class Request(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def do_POST(self):
        length = int(self.headers["Content-Length"])
        if length != 9:
            raise ValueError("unexpected fixture content length")
        self.server.requests.append({
            "connection": self.server.connections,
            "method": self.command,
            "target": self.path,
            "version": self.request_version,
            "headers": [(name.lower(), value) for name, value in self.headers.items()],
            "bodyHex": self.rfile.read(length).hex(),
        })
        body = f"R{len(self.server.requests)}".encode("ascii")
        self.wfile.write(b"HTTP/1.1 200 OK\r\nContent-Length: 2\r\n\r\n" + body)
        self.wfile.flush()

    def log_message(self, fmt, *args):
        pass


def verify_wire(work):
    expected = [
        {"connection": 1, "method": "POST", "target": "/fork?base=1", "version": "HTTP/1.1",
         "headers": [("host", "localhost"), ("content-length", "9"), ("x-branch", value)],
         "bodyHex": b"wire\x00body".hex()}
        for value in ("alpha", "beta", "base")
    ]
    observations = {}
    for case in CASES:
        label = case_name(*case)
        directory = work / label
        for executable in ("client", "audited"):
            with RecordingServer() as server:
                serving = threading.Thread(target=server.serve_forever, kwargs={"poll_interval": 0.02})
                serving.start()
                try:
                    start = time.perf_counter()
                    client = subprocess.run([directory / executable, str(server.server_port)],
                                            cwd=work, capture_output=True, text=True, timeout=8)
                    elapsed = time.perf_counter() - start
                finally:
                    server.shutdown()
                    serving.join()
                assert client.returncode == 0 and not server.errors, (label, executable, client, server.errors)
                assert server.connections == 1 and server.requests == expected, (label, executable, server.requests)
                close_count = "connections opened=1 closed=1\n" if executable == "audited" else ""
                assert client.stderr == close_count, (label, executable, client.stderr)
                observations[f"{label}/{executable}"] = {
                    "connections": server.connections, "requests": server.requests,
                    "nativeSocketAudit": client.stderr.strip(),
                    "runtimeSeconds": elapsed,
                }
    write_json(work / "wire-evidence.json", observations)
    print(f"Verified {len(observations)} HTTP/1.1 runs, 48 on-wire requests and eight native close audits.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("sdk", type=Path, help="the clyth-experimental prefix from the architecture build")
    parser.add_argument("--archives", type=Path, default=ROOT / ".build/official-sources")
    parser.add_argument("--web-release", type=Path, help="verify a candidate release.json and its exact source ZIP")
    parser.add_argument("--work", type=Path, required=True)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--prepare-only", action="store_true")
    mode.add_argument("--run-only", action="store_true")
    mode.add_argument("--headers-only", action="store_true", help="run the HttpRequest tests without opening sockets")
    args = parser.parse_args()
    work = args.work.resolve()
    if not args.run_only:
        prepare(args.sdk.resolve(), args.archives.resolve(), work, args.headers_only, args.web_release)
    if not args.prepare_only and not args.headers_only:
        verify_wire(work)
        exercise_published_services(work)


if __name__ == "__main__":
    main()
