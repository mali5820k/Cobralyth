#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 Muhammad H. Ali
# SPDX-License-Identifier: MIT
"""Import completed measurements into a trusted clyth-docs checkout and render it."""
import argparse
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile

from common import RESULTS


def identifier(value):
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,127}", value):
        raise ValueError("Invalid measurement ID")
    return value


def export_site(directory, campaign=None, endurance=None):
    """Stage both imports and a full render before publishing any changes."""
    root = Path(directory).expanduser().resolve(strict=True)
    if not campaign and not endurance:
        raise ValueError("Supply a campaign ID, an endurance ID or both")
    imports = []
    if campaign:
        imports.append(("import_benchmarks.py", RESULTS, "--campaign", identifier(campaign)))
    if endurance:
        imports.append(("import_endurance.py", RESULTS / "endurance" / identifier(endurance)))
    for script in ("build.sh", "tools/build_site.py", *(f"tools/{cmd[0]}" for cmd in imports)):
        if not (root / script).is_file():
            raise ValueError(f"Expected the clyth-docs repository root. Missing {script}")

    # Run the website's own validators. They also enforce the two-release
    # history and a matching HTTP executable for new endurance results.
    with tempfile.TemporaryDirectory() as tmp:
        stage = Path(tmp) / "site"
        shutil.copytree(root, stage, ignore=shutil.ignore_patterns(".git", ".build", "__pycache__"))
        env = os.environ.copy()
        pandoc = root / ".build/pandoc-1.17/pypandoc/files"
        if (pandoc / "pandoc").is_file():
            env["PATH"] = str(pandoc) + os.pathsep + env["PATH"]
        for script, *args in imports:
            subprocess.run([sys.executable, "-B", stage / "tools" / script, *args],
                           cwd=stage, check=True, env=env)
        subprocess.run(["bash", "build.sh"], cwd=stage, check=True, env=env)
        generated = ["assets/benchmarks/releases.json", "assets/benchmarks/endurance.json",
                     "tools/generated-pages.json", "index.html"]
        generated.extend(str(path.relative_to(stage)) for path in (stage / "docs").glob("*.html"))
        for rel in generated:
            src, dest = stage / rel, root / rel
            if not src.is_file() or (dest.is_file() and src.read_bytes() == dest.read_bytes()):
                continue
            if not dest.resolve().is_relative_to(root):
                raise ValueError(f"Output outside documentation checkout: {dest}")
            dest.parent.mkdir(parents=True, exist_ok=True)
            with tempfile.NamedTemporaryFile(dir=dest.parent, delete=False) as pending:
                pending.write(src.read_bytes())
            path = Path(pending.name)
            try:
                path.chmod(0o644)
                path.replace(dest)
            finally:
                path.unlink(missing_ok=True)
    print(f"Updated local benchmark pages in {root}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--id", help="Completed comparison campaign")
    parser.add_argument("--endurance-id", help="Completed full endurance run")
    parser.add_argument("--export-dir", required=True, help="Trusted clyth-docs checkout")
    args = parser.parse_args()
    export_site(args.export_dir, args.id, args.endurance_id)
