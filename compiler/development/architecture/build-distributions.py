#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 Muhammad H. Ali
# SPDX-License-Identifier: MIT
"""Package one staged v1.1.0 SDK and the compiler source that produced it."""
import argparse
import hashlib
from importlib.util import module_from_spec, spec_from_file_location
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
TAG = "v1.1.0"
SPEC = spec_from_file_location("release_formats", ROOT / "scripts/package-release.py")
formats = module_from_spec(SPEC)
SPEC.loader.exec_module(formats)


def write_source(archive, work):
    """Snapshot current source bytes, including maintained uncommitted v1.1.0 overlays."""
    source = work / "source"
    source.mkdir()
    listing = ROOT / "v1.1.0-source-files.json"
    if listing.is_file():
        names = json.loads(listing.read_bytes())
    else:
        raw = subprocess.check_output(["git", "ls-files", "--cached", "-z"], cwd=ROOT)
        names = {os.fsdecode(p) for p in raw.split(b"\0") if p}
        for folder in [HERE, ROOT / "compiler/development"]:
            # Only the active development directory is shipped; unrelated historical
            # experiments are available in the compiler's ordinary repository.
            paths = folder.rglob("*") if folder == HERE else folder.glob("*.md")
            names.update(p.relative_to(ROOT).as_posix() for p in paths
                         if p.is_file() and "__pycache__" not in p.parts and not p.name.endswith(".pyc"))
        frontend = ROOT / "compiler/frontend"
        names.update(f"compiler/frontend/{unit}" for unit in
                     ["sources.txt", *(frontend / "sources.txt").read_text().splitlines()])
        names.add("scripts/archived_license_inputs.py")
        names.add("benchmarks/harness/endurance.py")
        names.add("benchmarks/harness/http/load_test.go")
        names.add("benchmarks/harness/website_export.py")
        names.add("build.sh")
        names.update("clyth-stdlib/" + rel for rel in
                     (ROOT / "clyth-stdlib/release-files.txt").read_text().splitlines())
        # The pre-clean shortcut points into the excluded historical tree.
        names = sorted(n for n in names if n != "compiler/history/pre-clean"
                       and not n.startswith(("historical/", ".github/", "artifacts/")))
    # Limit top-level prose to the public README and required notices.
    public_docs = {"README.md", "ExternalLicenses.md", "THIRD_PARTY_PROVENANCE.md",
                   "UPSTREAM_PROVENANCE.md"}
    names = [name for name in names if "/" in name or not name.lower().endswith(".md")
             or name in public_docs]
    if len(names) != len(set(names)):
        raise ValueError("duplicate source entry")
    frozen = json.loads((ROOT / "tests/release/publication/bootstrap-inputs.json").read_bytes())
    if set(frozen) - set(names):
        raise ValueError("source distribution omits a frozen bootstrap input")
    for name in names:
        rel = Path(name)
        if rel.is_absolute() or ".." in rel.parts or name == "v1.1.0-source-files.json":
            raise ValueError("invalid compiler source path: " + name)
        src = ROOT / rel
        dst = source / rel
        dst.parent.mkdir(exist_ok=True, parents=True)
        if src.is_symlink() and not src.resolve(strict=True).is_relative_to(ROOT):
            raise ValueError("source link points outside the repository: " + name)
        shutil.copy2(src, dst, follow_symlinks=False)
    for link in (source / name for name in names):
        if link.is_symlink() and (not link.exists() or not link.resolve().is_relative_to(source.resolve())):
            raise ValueError(f"source archive contains a dangling or external link: {link.relative_to(source)}")
    formats.write_json(source / listing.name, names)
    subprocess.run(["python3", "-B", source / "tests/release/publication/check-frozen-inputs.py"], check=True)
    formats.tar_gz(archive, source, "flags=rh;s|^|clyth-1.1.0/|", sorted(p.name for p in source.iterdir()))


def verify_prefix(prefix):
    receipt = formats.read_json(prefix / "share/clyth/v1.1.0.json")
    files = formats.read_json(prefix / "share/clyth/payload.json")
    expected = set(files) | {"share/clyth/payload.json"}
    present = {p.relative_to(prefix).as_posix() for p in prefix.rglob("*") if p.is_file() or p.is_symlink()}
    if present != expected:
        raise ValueError(f"SDK file inventory changed: {sorted(present ^ expected)}")
    for name, meta in files.items():
        p = prefix / name
        if "link" in meta:
            if os.readlink(p) != meta["link"] or not p.resolve(strict=True).is_relative_to(prefix):
                raise ValueError(f"SDK link changed: {name}")
        elif p.is_symlink() or formats.sha(p) != meta["sha256"] or p.stat().st_mode & 0o777 != meta["mode"]:
            raise ValueError(f"SDK file changed: {name}")
    return receipt


def verify_library(prefix):
    """Release the same source the staged compiler actually imported.

    Packaging generates extra license sidecars and strips some development
    tests. Compare every shipped source and require every manifest input in
    both trees. A stage from before an edit must be rebuilt before release.
    """
    checkout = ROOT / "clyth-stdlib"
    library = prefix / "share/clyth/stdlib"
    names = {row["name"] for row in formats.read_json(checkout / "core/modules.json")}
    installed = {p.name for p in (library / "modules").iterdir() if p.is_dir()}
    if names != installed:
        raise ValueError("SDK and checkout have different standard modules")
    packages = [(checkout / "core", library)]
    packages.extend((checkout / "modules" / name, library / "modules" / name)
                    for name in sorted(names))
    for source, stage in packages:
        required = {"sources.txt", "package.json"}
        required.update((source / "sources.txt").read_text().splitlines())
        roots = [stage / "src"] if stage == library else [stage]
        for folder in roots:
            required.update(p.relative_to(stage).as_posix() for p in folder.rglob("*")
                            if p.suffix in {".clyth", ".c", ".h"})
        for name in sorted(required):
            src, shipped = source / name, stage / name
            if not (src.is_file() and shipped.is_file() and formats.sha(src) == formats.sha(shipped)):
                raise ValueError(f"SDK source differs from checkout: {src.relative_to(ROOT)}")


def finish_release(release, prefix, receipt, arm64=None, arm=None):
    """Keep standalone downloads beside the SDK and cover every asset once."""
    for editor in sorted((prefix / "share/clyth/editors").iterdir()):
        if editor.is_file():
            shutil.copy2(editor, release / editor.name)

    targets = [("x86_64", prefix)]
    if arm:
        targets.append(("aarch64", arm64))
    for arch, sdk in targets:
        for suffix in ("", ".licenses.json"):
            shutil.copy2(sdk / "bin" / ("cdb" + suffix), release / ("cdb-linux-" + arch + suffix))
    for name in ("README.md", "LICENSE"):
        shutil.copy2(HERE / "cdb" / name, release / ("cdb-" + name))
    shutil.copy2(prefix / "share/clyth/examples/cdb-workshop/native.clyth", release)

    assets = {}
    for path in sorted(release.iterdir()):
        if not path.is_file() or path.name in {"manifest.json", "SHA256SUMS"}:
            raise ValueError(f"Unexpected release entry: {path.name}")
        assets[path.name] = {"sha256": formats.sha(path), "bytes": path.stat().st_size}
    manifest = {"release": TAG, "platform": "x86_64-linux-musl", "sdk": receipt,
                "assets": assets}
    if arm:
        manifest["targets"] = {"x86_64-linux-musl": receipt, "aarch64-linux-musl": arm}
    formats.write_json(release / "manifest.json", manifest)
    sums = [formats.sha(p) + "  " + p.name for p in sorted(release.iterdir())]
    (release / "SHA256SUMS").write_text("\n".join(sums) + "\n")
    subprocess.run(["sha256sum", "--strict", "-c", "SHA256SUMS"], cwd=release, check=True)


def package(prefix, out, scratch, arm64=None):
    receipt = verify_prefix(prefix)
    verify_library(prefix)
    host = formats.read_json(prefix/'lib/clyth/releases'/receipt['sdk']/'bootstrap-receipt.json')
    frontend = ROOT / "compiler/frontend"
    active = {p.name: formats.sha(p) for p in [frontend / "sources.txt", *frontend.glob("*.clyth")]}
    if active != host["compilerSources"]:
        raise ValueError("the staged SDK was built from different compiler/frontend sources")
    arm = None
    if arm64:
        arm = verify_prefix(arm64)
        verify_library(arm64)
        if (arm['target']!='aarch64-linux-musl' or arm['release']!=TAG or
                arm['standardModulesSha256']!=receipt['standardModulesSha256'] or
                arm['stages'][1]['llvm']!=arm['stages'][0]['llvm'] or
                any(row['frontend']!=arm['frontendSha256'] for row in arm['stages'])):
            raise ValueError('ARM SDK release, standard modules or convergence mismatch')
        cross = formats.read_json(arm64/'lib/clyth/releases'/arm['sdk']/'bootstrap-receipt.json')
        if host['compilerSources']!=cross['compilerSources']:
            raise ValueError('frontend source mismatch across SDK architectures')
    os.environ.update(SOURCE_DATE_EPOCH=str(formats.ARCHIVE_EPOCH), LC_ALL="C", TZ="UTC")
    os.umask(0o022)
    if out.exists():
        raise ValueError("choose a fresh artifact directory")
    out.parent.mkdir(parents=True, exist_ok=True)
    scratch.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=scratch) as temp, tempfile.TemporaryDirectory(dir=out.parent) as staging:
        work = Path(temp)
        release = Path(staging) / TAG
        release.mkdir()
        payload = work / "payload"
        usr = payload / "usr"
        shutil.copytree(prefix, usr, symlinks=True)
        for p in [*usr.rglob("*"), usr, payload]:
            os.utime(p, (formats.ARCHIVE_EPOCH, formats.ARCHIVE_EPOCH), follow_symlinks=False)
        formats.tar_gz(release / "clyth-1.1.0-linux-x86_64.tar.gz", usr,
                       "flags=rh;s|^|clyth-1.1.0/|", ["bin", "lib", "share"])
        if arm:
            formats.tar_gz(release / "clyth-1.1.0-linux-aarch64.tar.gz", arm64,
                           "flags=rh;s|^|clyth-1.1.0/|", ["LICENSE","bin","lib","share"])
        # No temporary DEBIAN metadata may enter the RPM or portable archive.
        formats.deb(work, payload, release / "clyth_1.1.0-1_amd64.deb", "1.1.0-1")
        formats.rpm(work, payload, release / "clyth-1.1.0-1.x86_64.rpm", "1.1.0", 1)
        write_source(release / "clyth-1.1.0-source.tar.gz", work)
        finish_release(release, usr, receipt, arm64, arm)
        release.rename(out)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--prefix", type=Path, required=True, help="fresh stage-sdk.py installation")
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--work", type=Path, default=ROOT / ".build/v1.1.0-packaging")
    parser.add_argument("--arm64",type=Path,help="optional complete stage-aarch64.py CLI installation")
    args = parser.parse_args()
    package(args.prefix.resolve(), args.out.resolve(), args.work.resolve(), args.arm64.resolve() if args.arm64 else None)
