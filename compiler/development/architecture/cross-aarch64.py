#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 Muhammad H. Ali
# SPDX-License-Identifier: MIT
"""Build a standalone Clyth application on x86-64 for 64-bit Linux on ARM."""
import argparse
import json
import os
from pathlib import Path
import platform
import runpy
import shutil
import subprocess
import tempfile

from build import digest

HERE = Path(__file__).resolve().parent


def compiler(prefix, target):
    sdk = (prefix / "bin/clythc").resolve(strict=True).parents[1]
    proof = json.loads((sdk / "bootstrap-receipt.json").read_bytes())
    manifest = json.loads((sdk / "target-library.json").read_bytes())
    if not (manifest["target"] == target and proof["converged"] and
            proof["frontendSha256"] == digest(sdk / "libexec/frontend")):
        raise ValueError(f"unverified or wrong-architecture SDK in {prefix}")
    return sdk, proof["compilerSources"]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--host-sdk", type=Path, required=True)
    parser.add_argument("--target-sdk", type=Path, required=True)
    parser.add_argument("source", type=Path)
    parser.add_argument("-o", "--output", type=Path, required=True)
    args = parser.parse_args()
    if platform.machine() != "x86_64" or not shutil.which("qemu-aarch64-static"):
        parser.error("requires Linux x86-64 and qemu-aarch64-static")
    host, sources = compiler(args.host_sdk.resolve(), "x86_64-linux-musl")
    target, arm_sources = compiler(args.target_sdk.resolve(), "aarch64-linux-musl")
    if sources != arm_sources:
        parser.error("use host and target SDKs built from the same compiler sources")
    if args.source.resolve() == args.output.resolve():
        parser.error("choose an output different from the source")
    # Run the ARM frontend with its own prelude, target ABI, module catalog
    # and native archives. Only the import scanner and linker run on the host.
    # All driver substitutions happen inside the temporary tree.
    with tempfile.TemporaryDirectory(prefix="clyth-arm64-") as folder:
        root = Path(folder)
        (root / "share").symlink_to(args.target_sdk.resolve() / "share")
        sdk = root / "lib/clyth/releases" / target.name
        shutil.copytree(target, sdk, symlinks=True, ignore=shutil.ignore_patterns("zig"))
        (sdk / "zig").symlink_to(host / "zig")
        shutil.copyfile(host / "libexec/stdlib-imports", sdk / "libexec/stdlib-imports")
        driver, _ = runpy.run_path(str(HERE / "build-aarch64.py"))["cross_driver"](sdk)
        env = dict(os.environ, CLYTH_INTERNAL_STDLIB="1")
        subprocess.run([driver, "build", args.source.resolve(), "-o", args.output.absolute()],
                       check=True, env=env)
        with args.output.open("rb") as binary:
            header = binary.read(20)
        if header[:6] != b"\x7fELF\x02\x01" or header[18:20] != b"\xb7\x00":
            raise ValueError("missing ARM64 Linux executable")
        print(f"Built {args.output} for Linux ARM64")


if __name__ == "__main__":
    main()
