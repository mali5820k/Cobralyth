#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 Muhammad H. Ali
# SPDX-License-Identifier: MIT
"""Compile the README examples and LAEC-OG listings using a complete SDK."""
import argparse
import json
from pathlib import Path
import re
import shutil
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parents[3]


def listings(path):
    heading = None
    lines = iter((ROOT / path).read_text().splitlines(keepends=True))
    for line in lines:
        if line.startswith("#"):
            heading = line.lstrip("# ").strip()
        if line.strip() == "```clyth":
            body = []
            for line in lines:
                if line.strip() == "```":
                    break
                body.append(line)
            else:
                raise ValueError(f"Unclosed listing in {heading}")
            yield heading, "".join(body)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("cli", help="path to the SDK's clyth executable")
    cli = shutil.which(parser.parse_args().cli)
    if not cli:
        parser.error("cannot find clyth")
    cli = Path(cli).absolute()
    with tempfile.TemporaryDirectory() as folder:
        project = Path(folder) / "guide"
        subprocess.run([cli, "new", project.name], cwd=folder, check=True, capture_output=True)
        manifest = project / "project.json"
        settings = json.loads(manifest.read_text())
        if settings["Build"].get("ModuleSemantics") != "copy-by-default":
            raise ValueError("unexpected generated project mode")

        def check(label, source, mode, output="", error=None):
            if mode == "unset":
                settings["Build"].pop("ModuleSemantics", None)
            else:
                settings["Build"]["ModuleSemantics"] = mode + "-by-default"
            manifest.write_text(json.dumps(settings, indent=2) + "\n")
            (project / "main.clyth").write_text(source)
            result = subprocess.run([cli, "build"], cwd=project, text=True, capture_output=True, timeout=120)
            log = result.stdout + result.stderr
            if error:
                if result.returncode != 1 or any(part not in log for part in error):
                    raise ValueError((label, mode, error, log))
                print(mode, label, error[0])
                return
            if result.returncode:
                raise ValueError((label, mode, log))
            run = subprocess.run(["./app"], cwd=project, text=True, capture_output=True, timeout=10)
            if run.returncode or run.stdout != output:
                raise ValueError((label, mode, run.returncode, run.stdout, run.stderr))
            print(mode, label, "passed")

        examples = dict(listings("README.md"))
        scores = ("Copying and borrowing", examples["Copying and borrowing"])
        parsers = ("Using the SDK", examples["Using the SDK"])
        for mode in ("share", "copy", "unset"):
            check(*scores, mode, "12 12 5\n" if mode == "share" else "5 12 5\n")
        for mode in ("share", "copy", "unset"):
            check(*parsers, mode, "Orbit\n")
        errors = {
            "A removed element": ("CLY2101", "'saved'"),
        }
        programs = list(listings("compiler/development/SHARING_LIMITS.md"))
        for heading, body in programs:
            check(heading, body, "share", error=errors.pop(heading, None))
        if errors:
            raise ValueError(f"Missing counterexamples: {list(errors)}")
        [packet] = [body for _, body in programs if "Packet earlier = current;" in body]
        check("in-place edit", packet.replace("Vector<int32> incoming = [30];\n    current.values = incoming;",
                                               "current.values[0] = 30;"), "share")
        check("current packet only", packet.replace("return earlier.values", "return current.values")
              .replace("edit(true) != 10", "edit(true) != 30"), "share")
        [meter] = [body for _, body in programs if "Meter saved = active;" in body]
        for label, declaration in (("short", "Meter {} = view {};"), ("full", "view<Meter> {} = {};")):
            variant = meter.replace("Meter active = first;", declaration.format("active", "first"))
            variant = variant.replace("Meter saved = active;", declaration.format("saved", "active"))
            check(label, variant, "share")
            check(label, variant, "copy", error=("CLY2101", "'saved'"))


if __name__ == "__main__":
    main()
