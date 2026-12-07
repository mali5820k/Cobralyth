#!/usr/bin/env python3
"""Build and test the synchronized OG runtime from Clyth sources."""

import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess


ROOT = Path(__file__).resolve().parents[2]
TARGET = "x86_64-linux-musl"
MODULES = ("dynamic_runtime.clyth", "cleanup_scheduler.clyth")


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--compiler", type=Path, required=True)
    parser.add_argument("--zig", type=Path, required=True)
    parser.add_argument("--work", type=Path, required=True)
    args = parser.parse_args()
    work = args.work.resolve()
    if not work.is_relative_to(ROOT) or work == ROOT:
        parser.error("--work must be a dedicated project-local directory")
    work.mkdir(parents=True, exist_ok=False)

    compiler, zig = args.compiler.resolve(), args.zig.resolve()
    env = dict(os.environ, CLYTH_ZIG=str(zig), CLYTH_HOME=str(ROOT),
               CLYTH_DISTRIBUTION_ROOT=str(ROOT), CLYTH_KEEP_TEMP="1",
               CLYTH_PROFILE_PIPELINE="1", CLYTH_OG_AUDIT="1")
    for gate in ("CLYTH_OWNERSHIP_MODE", "CLYTH_CORE_JOBS", "CLYTH_SEMANTIC_JOBS",
                 "CLYTH_OG_RUNTIME_ARCHIVE"):
        env.pop(gate, None)
    for key, name in (("TMPDIR", "tmp"), ("XDG_CACHE_HOME", "cache"),
                      ("ZIG_LOCAL_CACHE_DIR", "zig-local-cache"),
                      ("ZIG_GLOBAL_CACHE_DIR", "zig-global-cache")):
        directory = work / name
        directory.mkdir()
        env[key] = str(directory)

    fixture = ROOT / "og/tests/runtime/dynamic_runtime_test.clyth"
    executable = work / "runtime-test"
    command = [str(compiler), "build", str(fixture), "--mecc=false", "-j1",
               "--target", TARGET, "-o", str(executable)]
    build_log = work / "build.log"
    with build_log.open("wb") as log:
        subprocess.run(command, env=env, cwd=ROOT, stdout=log,
                       stderr=subprocess.STDOUT, timeout=300, check=True)
    run_log = work / "run.log"
    with run_log.open("wb") as log:
        subprocess.run([executable], env=env, cwd=ROOT, stdout=log,
                       stderr=subprocess.STDOUT, timeout=30, check=True)
    audit = json.loads(next(line.removeprefix("OG_AUDIT ") for line in
                            run_log.read_text().splitlines() if line.startswith("OG_AUDIT ")))
    if any(audit[key] for key in ("liveEntities", "liveRegions", "dynamicGuards")):
        raise RuntimeError("Clyth OG runtime test left live obligations")

    threaded_fixture = ROOT / "og/tests/runtime/dynamic_runtime_threads_test.clyth"
    threaded_executable = work / "runtime-threads-test"
    threaded_command = [str(compiler), "build", str(threaded_fixture), "--mecc=false", "-j1",
                        "--target", TARGET, "-o", str(threaded_executable)]
    with (work / "thread-build.log").open("wb") as log:
        subprocess.run(threaded_command, env=env, cwd=ROOT, stdout=log,
                       stderr=subprocess.STDOUT, timeout=300, check=True)
    with (work / "thread-run.log").open("wb") as log:
        subprocess.run([threaded_executable], env=env, cwd=ROOT, stdout=log,
                       stderr=subprocess.STDOUT, timeout=30, check=True)
    thread_audit = json.loads(next(line.removeprefix("OG_AUDIT ") for line in
                                  (work / "thread-run.log").read_text().splitlines()
                                  if line.startswith("OG_AUDIT ")))
    if any(thread_audit[key] for key in ("liveEntities", "liveRegions", "dynamicGuards")):
        raise RuntimeError("threaded Clyth OG runtime test left live obligations")

    lines = build_log.read_text().splitlines()
    prefix = "temporary build directory: "
    directory = Path(next(line.removeprefix(prefix) for line in lines if line.startswith(prefix)))
    objects = {}
    for line in lines:
        if line.startswith("CLYTH_UNIT_PARTITION "):
            _, number, path = line.split(" ", 2)
            path, _, count = path.rsplit(" ", 2)
            name = Path(path).name
            if name in MODULES:
                if name in objects or count != "1":
                    raise RuntimeError("unexpected OG runtime partition layout")
                objects[name] = directory / f"unit-{number}.o"
    if objects.keys() != set(MODULES):
        raise RuntimeError("missing OG runtime objects in compiler log")

    archive = work / "libclyth_og.a"
    subprocess.run([zig, "ar", "rcs", archive, *(objects[name] for name in MODULES)],
                   env=env, cwd=ROOT, timeout=30, check=True)
    receipt = dict(command=command, target=TARGET, archiveSha256=digest(archive),
                   compilerSha256=digest(compiler), zigSha256=digest(zig), audit=audit,
                   threadAudit=thread_audit, threadCommand=threaded_command,
                   sources={name: digest(ROOT / "og/runtime" / name) for name in MODULES})
    (work / "archive-receipt.json").write_text(json.dumps(receipt, indent=2) + "\n")
    print(archive)


if __name__ == "__main__":
    main()
