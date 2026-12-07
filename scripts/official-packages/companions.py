# SPDX-FileCopyrightText: 2022 Muhammad H. Ali (mali5820k)
# SPDX-License-Identifier: MIT
"""Move the verified optional Linux helpers to an independently installable release."""
import gzip
import hashlib
import json
import os
from pathlib import Path
import shutil
import tarfile


def digest(path):
    with path.open("rb") as handle:
        return hashlib.file_digest(handle, "sha256").hexdigest()


def pinned_files(pin):
    files = {}
    for tool, group in (("http-workers", "http"), ("serial-session", "serial")):
        notices = tool + ".licenses.json"
        for name, path in ((tool, "bin/" + tool), (notices, "share/licenses/clyth/tools/" + notices)):
            files[path] = (("bin/" if name == tool else "notices/") + name, pin["ecosystem"][group][name])
    for path, expected in pin["tlsPayload"].items():
        if path.startswith("lib/clyth/tlsserver/") and "sha256" in expected:
            name = Path(path).name
            dest = "notices/" if name.endswith(".json") else "bin/"
            files[path] = (dest + name, expected["sha256"])
    for path, sha in pin["ecosystem"]["clythp"].items():
        if path.startswith("share/licenses/"):
            files["lib/clyth/clythp/" + path] = ("notices/openssl/" + Path(path).name, sha)
    return files


def copy_pinned(prefix, out, wanted):
    if prefix.is_dir():
        for path, (dest, _) in wanted.items():
            shutil.copyfile(prefix / path, out / dest)
    else:
        with tarfile.open(prefix, "r|gz") as archive:
            for member in archive:
                root, _, local = member.name.partition("/")
                if root == "clyth-1.0.0" and local in wanted:
                    if not member.isfile():
                        raise ValueError(f"qualified SDK tool is not a file: {local}")
                    with (out / wanted[local][0]).open("wb") as sink:
                        shutil.copyfileobj(archive.extractfile(member), sink)
    for path, (dest, expected) in wanted.items():
        target = out / dest
        if not target.is_file() or digest(target) != expected:
            raise ValueError(f"SDK helper changed from its frozen qualification: {path}")
        target.chmod(0o755 if dest.startswith("bin/") else 0o644)


def make(root, store, work, sdk, rows):
    prefix = "clyth-native-service-tools-0.1.0-x86_64-linux-musl"
    out = work / prefix
    for subdir in ("bin", "notices/openssl", "source"):
        (out / subdir).mkdir(parents=True)
    original = json.loads((root / "compiler/distribution/qualification-r3.json").read_bytes())
    wanted = pinned_files(original)
    copy_pinned(sdk, out, wanted)
    files = ("compiler/production-release.txt", "compiler/distribution/qualification-r3.json",
             "ecosystem/clythp/build-tls-provider.sh", "ecosystem/clythp/native/notices.py",
             "scripts/package-tls-tools.py", "packages/native/h2o/sources.txt.licenses.json",
             "ExternalLicenses.json","third-party/h2o-bench/openssl-3.5.9.tar.gz")
    for path in files:
        dest = out / "source" / path
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(root / path, dest)
    openssl = next(c for c in json.loads((root / "ExternalLicenses.json").read_bytes())["components"] if c["id"] == "openssl")
    for pin in openssl["vendoredFiles"]:
        if digest(out / "source" / pin["path"]) != pin["sha256"]:
            raise ValueError("OpenSSL reproduction input differs from the licensing record")
    (out / "source/ecosystem/clythp/build-tls-provider.sh").chmod(0o755)
    sources = out / "source/registry"
    (sources / "locks").mkdir(parents=True)
    (sources / "objects").mkdir()
    entries = set()
    for key in ("tlsio@0.2.1", "tlsserver@0.1.0", "web@0.1.0", "serial@0.1.2"):
        lock = store / "locks" / (key + ".lock")
        shutil.copyfile(lock, sources / "locks" / lock.name)
        for entry in lock.read_text().splitlines()[1:]:
            entries.add(entry)
            identity = entry.split("\t")[0]
            row = rows[identity]
            for field in ("source", "notices"):
                src = store / row[field]
                hasher = hashlib.blake2b(src.read_bytes(), digest_size=32)
                obj = store / "objects" / hasher.hexdigest()
                dest = sources / "objects" / obj.name
                if not dest.exists():
                    shutil.copyfile(obj, dest)
    (sources / "index").write_text("clythp-index-v1\n" + "".join(e + "\n" for e in sorted(entries)))
    shutil.copyfile(root / "LICENSE", out / "LICENSE")
    shutil.copyfile(root / "scripts/official-packages/service-tools.md", out / "README.md")
    shutil.copyfile(root / "scripts/official-packages/rebuild-service-tools.sh", out / "source/rebuild.sh")
    manifest = dict(schemaVersion=1, version="0.1.0", qualification="Linux x86-64 musl packaging of frozen revision 3 helpers",
                    installedFiles={dest: sha for dest, sha in wanted.values()},
                    sources={p.relative_to(out).as_posix(): digest(p) for p in sorted((out/"source").rglob("*")) if p.is_file()})
    (out / "manifest.json").write_text(json.dumps(manifest, sort_keys=True, indent=2) + "\n")
    artifact = work / (prefix + ".tar.gz")
    with artifact.open("wb") as raw, gzip.GzipFile(filename="", fileobj=raw, mode="wb", compresslevel=1, mtime=0) as gz:
        with tarfile.open(fileobj=gz, mode="w", format=tarfile.GNU_FORMAT) as archive:
            for path in sorted(out.rglob("*")):
                if path.is_file():
                    info = archive.gettarinfo(path, arcname=prefix + "/" + path.relative_to(out).as_posix())
                    info.uid = info.gid = info.mtime = 0
                    info.uname = info.gname = ""
                    info.mode = 0o755 if os.access(path, os.X_OK) else 0o644
                    with path.open("rb") as data:
                        archive.addfile(info, data)
    return artifact
