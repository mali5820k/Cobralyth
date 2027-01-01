#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 Muhammad H. Ali
# SPDX-License-Identifier: MIT
"""Rebuild the SDK's Clyth package-manager core with an opt-in native HTTPS client."""
import argparse
from pathlib import Path
import shutil
import subprocess
from canonical_tools import unpack

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]


def build(cli, store, work, modules=None):
    work.mkdir(parents=True)
    src = work / "src"
    shutil.copytree(ROOT / "ecosystem/clythp/src", src)
    subprocess.run(["patch", "--batch", "--fuzz=0", "-p1", "-i", HERE / "clythp-native-https.patch"], cwd=src, check=True)
    # This client operates on external packages only.
    main = src / "main.clyth"
    main.write_text(main.read_text().replace("clythp 0.3.2", "clythp 0.3.4"))
    (src / "project.json").write_text('{"Build":{"ModuleSemantics":"copy-by-default"}}\n')
    # The package manager cannot require a network installation of itself.
    # Use the same reviewed ZIP and license objects as the installed SDK.
    names = ("clyth-tls", "c-openssl", "clyth-http")
    # During bootstrap the package client must exist before it can create the
    # local registry. Compile its imports directly from the checked SDK source.
    libraries = ({name: modules / name for name in names} if modules else
                 unpack(store, work / "official", set(names)))
    flags = []
    for name in names:
        mod = work / (name + ".cmod")
        subprocess.run([cli, "build-module", libraries[name], "--no-packages",
                        "--name", name, *flags, "-o", mod], cwd=work, check=True)
        flags.extend(["--module", name + "=" + str(mod)])
    subprocess.run([cli, "build", src, "--no-packages", *flags,
                    "-o", work / "clythp-core"], cwd=work, check=True)
    print(work / "clythp-core")


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--compiler", type=Path, required=True)
    source = p.add_mutually_exclusive_group(required=True)
    source.add_argument("--official-store", type=Path)
    source.add_argument("--source-modules", type=Path)
    p.add_argument("--work", type=Path, required=True)
    a = p.parse_args()
    build(a.compiler.absolute(), a.official_store and a.official_store.resolve(), a.work.resolve(),
          a.source_modules and a.source_modules.resolve())
