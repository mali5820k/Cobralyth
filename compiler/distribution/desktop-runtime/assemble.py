#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 Muhammad H. Ali
# SPDX-License-Identifier: MIT
"""Assemble an SDK-private desktop directory and seal its file identities."""
import argparse
import gzip
import hashlib
import json
from pathlib import Path
import shutil
import tarfile

RENDERER_SHA256 = "40ebfaad91d2d765c1dc9af87d07dda531a35da034e069d6144e244be2e66e9d"
ROOT = "clyth-cdb-renderer-1.0.0-4-x86_64-linux-musl"
ASSETS = (
    "libexec/graphics", "share/notices/graphics.notices.zip",
    "share/fonts/Inter-Regular.ttf", "share/fonts/Inter-SemiBold.ttf",
    "share/fonts/LiberationMono-Regular.ttf", "share/fonts/Inter-OFL.txt",
    "share/fonts/Liberation-OFL.txt",
)

def sha(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()

def seal(files, archive):
    """Write stable regular files in the supplied mapping using portable archive metadata."""
    archive.parent.mkdir(parents=True, exist_ok=True)
    staged = archive.with_name(archive.name + ".partial")
    with staged.open("wb") as raw, gzip.GzipFile(fileobj=raw, mode="wb", filename="", mtime=0, compresslevel=6) as compressed:
        with tarfile.open(fileobj=compressed, mode="w|", format=tarfile.GNU_FORMAT) as output:
            for name, path in sorted(files.items()):
                item = tarfile.TarInfo(name)
                item.size = path.stat().st_size
                item.mode = 0o755 if path.stat().st_mode & 0o111 else 0o644
                with path.open("rb") as contents:
                    output.addfile(item, contents)
    staged.replace(archive)
    archive.with_name(archive.name + ".sha256").write_text(f"{sha(archive)}  {archive.name}\n")

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("runtime", "renderer", "out", "archive"):
        parser.add_argument("--" + name, required=True, type=Path)
    args = parser.parse_args()
    if sha(args.renderer) != RENDERER_SHA256:
        parser.error("renderer archive differs from the qualified Studio build")
    if args.out.exists():
        parser.error("choose a fresh output directory")
    shutil.copytree(args.runtime, args.out)
    with tarfile.open(args.renderer) as package:
        for name in ASSETS:
            member = package.getmember(ROOT + "/" + name)
            assert member.isfile()
            dst = args.out / name
            dst.parent.mkdir(parents=True, exist_ok=True)
            with dst.open("wb") as stream:
                shutil.copyfileobj(package.extractfile(member), stream)
            dst.chmod(0o755 if name == "libexec/graphics" else 0o644)
    files = {path.relative_to(args.out).as_posix():path for path in args.out.rglob("*") if path.is_file()}
    entries = [[path.relative_to(args.out).as_posix(), sha(path)] for path in sorted(files.values())]
    print("treeSha256", hashlib.sha256(json.dumps(entries, separators=(",", ":")).encode()).hexdigest(), flush=True)
    seal(files, args.archive)
    print("archiveSha256", sha(args.archive))

if __name__ == "__main__":
    main()
