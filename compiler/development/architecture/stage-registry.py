#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 Muhammad H. Ali
# SPDX-License-Identifier: MIT
"""Assemble an offline clythp mirror from exact, independently built package release assets."""
import argparse
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
from tempfile import TemporaryDirectory


def assemble(entries, out, client):
    if out.exists():
        raise ValueError("select a new registry directory")
    out.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=out.parent) as temp:
        registry = Path(temp) / "registry"
        objects = registry / "objects"
        objects.mkdir(parents=True)
        rows = {}
        for metadata, base in entries:
            for row in metadata:
                key = row["name"] + "@" + row["version"]
                blobs = []
                for kind in ("source", "notices"):
                    resource = base / row[kind].rsplit("/", 1)[-1]
                    data = resource.read_bytes()
                    pin = hashlib.blake2b(data, digest_size=32).hexdigest()
                    if pin != row[kind + "Blake2b256"] or hashlib.sha256(data).hexdigest() != row[kind + "Sha256"]:
                        raise ValueError(f"{key} {kind} differs from release metadata")
                    blob = objects / pin
                    if not blob.exists():
                        shutil.copyfile(resource, blob)
                    blobs.append(pin)
                value = "\t".join((key, *blobs, ",".join(row["dependencies"]) or "-"))
                if key in rows and value != rows[key]:
                    raise ValueError("conflicting release identity: " + key)
                rows[key] = value
        (registry / "index").write_text("clythp-index-v1\n" + "".join(rows[k] + "\n" for k in sorted(rows)))
        subprocess.run([client, "--registry", registry, "export", "."], cwd=temp, check=True)
        locks = registry / "locks"
        locks.mkdir()
        # Historical locks are evidence, never an installation request. Rebuild
        # their exact metadata from pinned release rows without fetching packages.
        newest = {}
        for k in rows:
            name, version = k.split("@")
            newest[name] = max(newest.get(name, ()), tuple(map(int, version.split("."))))
        for k in sorted(rows):
            name, version = k.split("@")
            target = locks / (k + ".lock")
            if newest[name] == tuple(map(int, version.split("."))):
                subprocess.run([client, "--registry", registry, "lock", k, "-o", target],
                               cwd=temp, check=True, stdout=subprocess.DEVNULL)
                continue
            ordered, visiting = {}, set()

            def visit(pin):
                if pin in ordered:
                    return
                if pin not in rows or pin in visiting:
                    raise ValueError("missing or cyclic historical pin " + pin)
                visiting.add(pin)
                deps = rows[pin].split("\t")[3]
                if deps != "-":
                    for dep in deps.split(","):
                        visit(dep)
                visiting.remove(pin)
                ordered[pin] = rows[pin]

            visit(k)
            target.write_text("clythp-index-v1\n" + "".join(line + "\n" for line in ordered.values()))
        registry.rename(out)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--clythp", type=Path, required=True)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--base", type=Path, help="existing public registry JSON with downloaded assets beside it")
    p.add_argument("--release", action="append", type=Path, default=[], help="a package's release.json")
    p.add_argument("--include", action="append", default=[], help="base name@version to include")
    a = p.parse_args()
    releases = [( [json.loads(path.read_bytes())], path.parent) for path in a.release]
    if a.base:
        requested = set(a.include)
        base = json.loads(a.base.read_bytes())["packages"]
        selected = [r for r in base if r["name"] + "@" + r["version"] in requested]
        if len(selected) != len(requested):
            p.error("an included package is absent or duplicated in the base index")
        releases.append((selected, a.base.parent))
    assemble(releases, a.out.resolve(), a.clythp.resolve(strict=True))
