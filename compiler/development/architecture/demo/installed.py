#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 Muhammad H. Ali
# SPDX-License-Identifier: MIT
"""Build both packet-demo modules from source against the installed SDK's default library."""
import argparse
import json
import os
from pathlib import Path
import subprocess


def check(compiler, work):
    work.mkdir(parents=True)
    source = Path(__file__).resolve().parent
    env = dict(os.environ, XDG_DATA_HOME=str(work / "data"), XDG_CACHE_HOME=str(work / "cache"))
    def invoke(*args, **options):
        return subprocess.run([str(x) for x in args], cwd=work, env=env, text=True,
                              capture_output=True, **options)
    imports = []
    for module in ("packet", "reader"):
        unit = work / (module + ".cmod")
        r = invoke(compiler, "build-module", source / (module + ".clyth"), "--name", module, *imports, "-o", unit)
        if r.returncode:
            raise RuntimeError(r.stderr)
        imports.extend(["--module", module + "=" + str(unit)])
    for name in ("main", "expired"):
        result = invoke(compiler, "build", source / (name + ".clyth"), *imports, "-o", work / name)
        (work / (name + ".log")).write_text(result.stderr)
        if name == "main":
            if result.returncode:
                raise RuntimeError(result.stderr)
            observed = invoke(work / name, check=True).stdout
            if observed != "Payload bytes: 52 18\n":
                raise ValueError(observed)
            print(observed, end="")
        elif (not result.returncode or (work / name).exists()
              or "error[CLY2101]: 'bytes' refers to an object that no longer exists." not in result.stderr
              or "Backing lifetime ended here" not in result.stderr):
            raise ValueError("expected lifetime diagnostic: " + result.stderr)
        else:
            print(result.stderr, end="")
    (work / "receipt.json").write_text(json.dumps({"compiler": invoke(compiler, "--metadata", check=True).stdout,
                "output": observed, "rejected": "CLY2101"}, indent=2) + "\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("compiler", type=Path)
    parser.add_argument("work", type=Path)
    args = parser.parse_args()
    check(args.compiler.absolute(), args.work.resolve())
