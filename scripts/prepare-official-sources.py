#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 Muhammad H. Ali
# SPDX-License-Identifier: MIT
"""Restore release-pinned inputs for SDK packaging, ecosystem tests and benchmarking."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import tarfile
import tempfile
import urllib.request
import zipfile

ROOT = Path(__file__).resolve().parents[1]
LOCK = json.loads((ROOT / 'packages/official-sources.lock.json').read_bytes())


def digest(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def obtain(url, expected, cache, offline, local=None):
    path = local if local and local.is_file() else cache / url.rsplit('/', 1)[1]
    if not path.exists():
        if offline:
            raise SystemExit(f'Missing offline input: {path}')
        with tempfile.NamedTemporaryFile(dir=cache, delete=False) as output:
            tmp = Path(output.name)
        try:
            with urllib.request.urlopen(url, timeout=60) as source, tmp.open('wb') as target:
                shutil.copyfileobj(source, target)
            if digest(tmp) != expected:
                raise SystemExit(f'Checksum mismatch: {url}')
            tmp.replace(path)
        finally:
            tmp.unlink(missing_ok=True)
    if digest(path) != expected:
        raise SystemExit(f'Checksum mismatch: {path}')
    return path


def install(path, data, mode=0o644, link=False):
    if not path.parent.resolve().is_relative_to(ROOT):
        raise SystemExit(f'Unexpected parent: {path}')
    if path.is_symlink() or path.exists():
        if link and path.is_symlink() and os.readlink(path) == data:
            return
        if not link and not path.is_symlink() and path.read_bytes() == data and (path.stat().st_mode & 0o111) == (mode & 0o111):
            return
        raise SystemExit(f'Existing local file differs: {path}')
    path.parent.mkdir(parents=True, exist_ok=True)
    if link:
        if not (path.parent / data).resolve().is_relative_to(ROOT):
            raise SystemExit(f'Unexpected link target: {path}')
        path.symlink_to(data)
    else:
        with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as out:
            tmp = Path(out.name)
        try:
            tmp.write_bytes(data)
            tmp.chmod(mode)
            os.link(tmp, path)
        finally:
            tmp.unlink(missing_ok=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--offline', action='store_true')
    parser.add_argument('--cache', type=Path, default=ROOT/'.build/official-sources')
    parser.add_argument('--sdk-source', type=Path, default=ROOT/'artifacts/v1.0.0'/LOCK['sdkSource']['url'].rsplit('/',1)[1])
    args = parser.parse_args()
    args.cache.mkdir(parents=True, exist_ok=True)
    sdk = LOCK['sdkSource']
    archive = obtain(sdk['url'], sdk['sha256'], args.cache, args.offline, args.sdk_source)
    members = set()
    for spec in LOCK['packages'].values():
        package = obtain(spec['url'], spec['sha256'], args.cache, args.offline)
        with zipfile.ZipFile(package) as zipped:
            for name, expected in spec['files'].items():
                rel = Path(spec['path']) / name
                members.add(rel)
                data = zipped.read(name)
                if isinstance(expected, list):
                    expected, header = expected
                    # Reproduce the attribution header in the qualified SDK checkout.
                    data = header.encode() + b'\n' + data.partition(b'\n')[2]
                if hashlib.sha256(data).hexdigest() != expected:
                    raise SystemExit(f'Qualified source hash differs: {rel}')
                install(ROOT/rel, data, 0o755 if name in spec['executables'] else 0o644)
    with tarfile.open(archive, 'r:gz') as source:
        for entry in source:
            rel = Path(entry.name).relative_to('clyth-1.0.0')
            if '..' in rel.parts or rel in members or not any(rel.is_relative_to(r) for r in sdk['roots']):
                continue
            if entry.isfile():
                install(ROOT/rel, source.extractfile(entry).read(), entry.mode & 0o777)
            elif entry.issym():
                install(ROOT/rel, entry.linkname, link=True)
            elif not entry.isdir():
                raise SystemExit(f'Unexpected SDK archive member: {rel}')
    print(f'Prepared {len(members)} public package files plus qualified SDK integration inputs.')


if __name__ == '__main__':
    main()
