#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 Muhammad H. Ali
# SPDX-License-Identifier: MIT
"""Exercise grouped storage and forced fallback on a source-built HTTP range service."""
import argparse
from contextlib import closing, contextmanager
from hashlib import sha256
import http.client
import json
import os
from pathlib import Path
import re
import shutil
import socket
import subprocess
import time

HERE = Path(__file__).resolve().parent
COUNTS = (0, 1, 2, 11, 127, 256)
FUN = re.compile(r"(^define [^\n]*@(?:f|k\.status|k\.result)\.rangeManifest\(i32 (%\w+),[^\n]*\{\n)(.*?)(^\})", re.M | re.S)


@contextmanager
def client(exe, work, env, log):
    with closing(socket.socket()) as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    with log.open("w") as stderr, subprocess.Popen([exe, str(port)], cwd=work, env=env, stderr=stderr) as server:
        try:
            deadline = time.monotonic() + 5
            while True:
                try:
                    with socket.create_connection(("127.0.0.1", port), timeout=.25):
                        break
                except ConnectionRefusedError:
                    if server.poll() is not None or time.monotonic() > deadline:
                        raise
                    time.sleep(.02)
            with closing(http.client.HTTPConnection("127.0.0.1", port, timeout=4)) as conn:
                yield conn
        finally:
            if server.poll() is None:
                server.terminate()
            try:
                server.wait(timeout=5)
            except subprocess.TimeoutExpired:
                server.kill()
                server.wait()
                raise


def request(conn, n):
    conn.request("GET", f"/ranges/{n}")
    res = conn.getresponse()
    body = res.read()
    if 0 <= n <= 256:
        expected = "first,last\n" + "".join(f"{i*4096},{(i+1)*4096-1}\n" for i in range(n))
        status = 200
    else:
        expected, status = "invalid count", 400
    if res.status != status or body != expected.encode():
        raise AssertionError((n, res.status, body[:150]))
    return sha256(body).hexdigest()


def audited_ir(source, grouped):
    def observe(m):
        body = m[3].replace("body:\n", "body:\n  call void @range_begin(i32 " + m[2] + ")\n", 1)
        body, individual = re.subn(r"call ptr @malloc\(i64 ptrtoint \(ptr getelementptr \(%T.DownloadPart",
                                   "call ptr @range_individual(i64 ptrtoint (ptr getelementptr (%T.DownloadPart", body)
        body, reserves = re.subn(r"call ptr @malloc\(i64 (%r\d+)\)", r"call ptr @range_reserve(i64 \1)", body)
        if not individual or reserves != int(grouped):
            raise ValueError("range service allocation sites differ from the expected lowering")
        body = re.sub(r"^  ret ", "  call void @range_done()\n  ret ", body, flags=re.M)
        return m[1] + body + m[4]
    result, n = FUN.subn(observe, source)
    if n != 1:
        raise ValueError("expected one rangeManifest definition")
    return (result.replace("@free(", "@range_free(") + "\ndeclare void @range_begin(i32)\ndeclare void @range_done()\n"
            + "declare ptr @range_individual(i64)\ndeclare ptr @range_reserve(i64)\n")


def qualify(cli, project, work):
    work.mkdir(parents=True)
    sdk = cli.resolve().parents[1]
    env = dict(os.environ, XDG_DATA_HOME=str(work / "user-targets"),
               ZIG_LOCAL_CACHE_DIR=str(work / "zig-local"), ZIG_GLOBAL_CACHE_DIR=str(work / "zig-global"))
    def run(*cmd):
        subprocess.run(cmd, cwd=work, env=env, check=True)
    default = (sdk / "target-library.json").resolve()
    alt = work / "target"
    shutil.copytree(default.parent, alt)
    marks = ("EnableLocalBatchPlacement", "EnableDirectLocalBatch", "EnableDeferredLocalBatchFill")
    prelude = alt / "prelude"
    with prelude.open("ab") as stream:
        for name in marks:
            stream.write(f"\nstruct intrinsic_{name} {{}}\n".encode())
    manifest = json.loads(default.read_bytes())
    manifest.update(implementation="stdlib-batch-qualification", prelude=sha256(prelude.read_bytes()).hexdigest())
    alternate = alt / "manifest.json"
    alternate.write_text(json.dumps(manifest, sort_keys=True, indent=2) + "\n")
    run(cli, "install-stdlib", alternate, sha256(alternate.read_bytes()).hexdigest())
    results = {}
    for lane, options in [("ordinary", []), ("grouped", ["--target-library", alternate])]:
        folder = work / lane
        folder.mkdir()
        ir = folder / "program.ll"
        exe = folder / "service"
        run(cli, "build", HERE / "range-service.clyth", "--package-dir", project / ".clythp",
            "--package-lock", project / "clyth.lock", *options, "--emit-llvm", ir, "-o", exe)
        text = ir.read_text()
        function = FUN.search(text)
        if not function or ("%local.batch =" in function[0]) != (lane == "grouped"):
            raise ValueError("expected grouping only on the approved target")
        (folder / "range-manifest.ll").write_text(function[0])
        run("opt", "-passes=default<O2>", "-S", ir, "-o", folder / "optimized.ll")
        with client(exe, folder, env, folder / "service.log") as conn:
            results[lane] = {n: request(conn, n) for n in (*COUNTS, -1, 257)}
        objects = {"platform":sdk / "lib/platform.o", "standard":sdk / "lib/standard.o"}
        deps = []
        for name in ("h2wire", "web"):
            [path] = (project / ".clythp/current").glob(name + "@*")
            mod = folder / (name + ".cmod")
            run(cli, "build-module", path, "--name", name, *options, *deps, "-o", mod)
            deps += ["--module", name + "=" + str(mod)]
            obj = folder / (name + ".o")
            obj.write_bytes(subprocess.check_output(["ar", "p", mod, "unit.o"]))
            objects[name] = obj
        observed = []
        for name, obj in objects.items():
            path = folder / (name + "-observed.o")
            run("objcopy", "--redefine-sym", "free=range_free", obj, path)
            observed.append(path)
        audit = folder / "observed.ll"
        audit.write_text(audited_ir(text, lane == "grouped"))
        monitored = folder / "observed"
        run(sdk / "libexec/zig-c.sh", "-g0", "-O2", "-Wno-override-module", "-ffunction-sections",
            "-fdata-sections", "-Wl,--gc-sections", audit, *observed, HERE / "range-audit.c",
            sdk / "lib/allocator.o", "-o", monitored)
        for fail in ([False, True] if lane == "grouped" else [False]):
            settings = env.copy()
            if lane == "grouped":
                settings["RANGE_GROUPED"] = "1"
            if fail:
                settings["RANGE_FAIL_GROUP"] = "1"
            log = folder / ("fallback.log" if fail else "allocations.log")
            with client(monitored, folder, settings, log) as conn:
                for n in COUNTS:
                    request(conn, n)
            if len(log.read_text().splitlines()) != len(COUNTS):
                raise ValueError(f"incomplete allocation audit: {log}")
            print(lane, log.name, log.read_text().splitlines()[-1], flush=True)
    if results["ordinary"] != results["grouped"]:
        raise ValueError("wire responses differ")
    (work / "results.json").write_text(json.dumps(results, sort_keys=True, indent=2) + "\n")


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("compiler", type=Path)
    p.add_argument("locked_web_project", type=Path)
    p.add_argument("work", type=Path)
    a = p.parse_args()
    qualify(a.compiler.absolute(), a.locked_web_project.resolve(), a.work.resolve())
