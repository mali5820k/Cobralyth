#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 Muhammad H. Ali
# SPDX-License-Identifier: MIT
"""Build a clythp source release and an installable SDK target from the same sources."""
import argparse
import gzip
import hashlib
import io
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tarfile
import tempfile


def write_json(path, value):
    path.write_bytes((json.dumps(value, sort_keys=True, indent=2) + "\n").encode())


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cli", default=shutil.which("clythp"), type=Path, help="native clythp")
    parser.add_argument("--sdk", required=True, type=Path)
    parser.add_argument("--out", required=True, type=Path)
    args = parser.parse_args()
    if not args.cli or args.out.exists():
        parser.error("supply clythp and a new output directory")
    cli = args.cli.resolve(strict=True)
    root = Path(__file__).resolve().parent
    subprocess.run([sys.executable, "-B", root / "scripts/pack-modules.py", "--check"], check=True)
    package = json.loads((root / "package.json").read_bytes())
    out = args.out.resolve()
    out.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=out.parent) as temp:
        work = Path(temp)
        catalog = work / "catalog"
        target = work / "target"
        stage = work / "stage"
        stage.mkdir()
        subprocess.run([cli, "--registry", catalog, "publish", root], check=True)
        subprocess.run([cli, "--registry", catalog, "export", "."], check=True)
        row, = json.loads((catalog / "clyth-repo-store.json").read_bytes())["packages"]
        stem = package["name"]
        tag = "v" + package["version"]
        for field, suffix in (("source", ".zip"), ("notices", ".licenses.json")):
            name = stem + suffix
            data = (catalog / row[field]).read_bytes()
            (stage / name).write_bytes(data)
            row[field + "Sha256"] = hashlib.sha256(data).hexdigest()
            row[field] = package["repository"] + "/releases/download/" + tag + "/" + name
        row.update(repositoryName=stem, scope="Compiler-selected standard library and native target")
        write_json(stage / "release.json", row)
        members = {"LICENSE", "package.json", "sources.txt", "sources.txt.licenses.json",
                   "build-release.py", ".gitignore", *package["resources"],
                   *(root / "sources.txt").read_text().splitlines()}
        with (stage / (stem + ".tar.gz")).open("wb") as fp, gzip.GzipFile(filename="", fileobj=fp, mode="wb", mtime=0) as gz:
            with tarfile.open(fileobj=gz, mode="w", format=tarfile.USTAR_FORMAT) as tar:
                for name in sorted(members):
                    path = root / name
                    if not path.resolve(strict=True).is_relative_to(root) or path.is_symlink():
                        raise ValueError(name)
                    data = path.read_bytes()
                    hdr = tarfile.TarInfo(stem + "/" + name)
                    hdr.size = len(data)
                    hdr.mode = 0o644
                    tar.addfile(hdr, io.BytesIO(data))
        subprocess.run([sys.executable, "-B", root / "build-target.py", "--sdk", args.sdk.resolve(),
                        "--out", target], check=True)
        manifest = json.loads((target / "manifest.json").read_bytes())
        archive = stage / (stem + "-" + manifest["target"] + "-target.tar.gz")
        readme = ("# " + stem + "\n\nSource is packaged for clythp. The platform target contains the "
                  "Clyth prelude, checked native runtime ABI object, redistribution notices and target manifest. "
                  "Install the extracted manifest using the digest in target-manifest.sha256 and the "
                  "instructions in the repository README. The complete archive adds the offline modules pinned in modules.json. The SDK resolves imports offline. Applications need no setup command.\n")
        (stage / "RELEASE_NOTES.md").write_text(readme)
        (stage / "target-manifest.sha256").write_text(
            hashlib.sha256((target / "manifest.json").read_bytes()).hexdigest() + "  manifest.json\n")
        with archive.open("wb") as fp, gzip.GzipFile(filename="", fileobj=fp, mode="wb", mtime=0) as gz:
            with tarfile.open(fileobj=gz, mode="w", format=tarfile.USTAR_FORMAT) as tar:
                for file in sorted(target.iterdir()):
                    data = file.read_bytes()
                    hdr = tarfile.TarInfo("target/" + file.name)
                    hdr.size = len(data)
                    hdr.mode = 0o644
                    tar.addfile(hdr, io.BytesIO(data))
        (stage / "SHA256SUMS").write_text("".join(
            hashlib.sha256(f.read_bytes()).hexdigest() + "  " + f.name + "\n" for f in sorted(stage.iterdir())))
        stage.rename(out)


if __name__ == "__main__":
    main()
