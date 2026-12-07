#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 Muhammad H. Ali
# SPDX-License-Identifier: MIT
"""Check the unpacked publication handoff or verify its package assets after publication."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tarfile
import urllib.request

ROOT = Path(__file__).resolve().parents[3]
REGISTRY = 'clythp-public-registry'
INDEX = 'https://raw.githubusercontent.com/mali5820k/clythp-public-registry/main/clyth-repo-store.json'


def check_local():
    data = json.loads((ROOT / 'PUBLICATION_MANIFEST.json').read_bytes())
    if {p.name for p in ROOT.iterdir() if not p.is_dir()} != {'PUBLICATION_GUIDE.md','PUBLICATION_MANIFEST.json','SHA256SUMS'}:
        raise ValueError('unexpected top-level inventory')
    expected = {repo['name'] for repo in data['repositories']}
    actual = {f.name for f in ROOT.iterdir() if f.is_dir()}
    if expected != actual:
        raise ValueError(f'repository set differs: {sorted(expected ^ actual)}')
    for repo in data['repositories']:
        base = ROOT / repo['name']
        entries = {p.relative_to(base).as_posix(): p for p in base.rglob('*')
                   if p.is_file() or p.is_symlink()}
        permitted = set(repo['commitFiles'])
        for release in repo['releases']:
            permitted.update('artifacts/' + release['tag'] + '/' + a['file'] for a in release['assets'])
        if permitted != entries.keys():
            raise ValueError(f"{repo['name']} inventory differs: {sorted(permitted ^ entries.keys())[:8]}")
        for path, target in repo['symlinks'].items():
            symlink = entries[path]
            if not symlink.is_symlink() or str(symlink.readlink()) != target or not symlink.resolve(strict=True).is_relative_to(base.resolve()):
                raise ValueError(f'unexpected symbolic link: {symlink}')
        if {k for k,v in entries.items() if v.is_symlink()} != set(repo['symlinks']):
            raise ValueError(f"unexpected file type in {repo['name']}")
        executables = sorted(k for k in repo['commitFiles'] if not entries[k].is_symlink() and entries[k].stat().st_mode & 0o111)
        if executables != repo['executableFiles']:
            raise ValueError(f"executable permissions differ in {repo['name']}")
    subprocess.run(['sha256sum', '--quiet', '--strict', '-c', 'SHA256SUMS'], cwd=ROOT, check=True)
    print(f"Verified {len(expected)} repositories, publication checksums, source paths, modes and symbolic links.")


def verify_archive(archive):
    manifest = json.loads((ROOT/'PUBLICATION_MANIFEST.json').read_bytes())
    regular = {name: value for value, name in (
        line.split('  ', 1) for line in (ROOT/'SHA256SUMS').read_text().splitlines())}
    regular['SHA256SUMS'] = hashlib.sha256((ROOT/'SHA256SUMS').read_bytes()).hexdigest()
    links = {repo['name']+'/'+name: target for repo in manifest['repositories']
             for name, target in repo['symlinks'].items()}
    member_count = len(regular) + len(links)
    with tarfile.open(archive, 'r|gz') as entries:
        for member in entries:
            if member.name == ROOT.name and member.isdir():
                continue
            prefix = ROOT.name+'/'
            if not member.name.startswith(prefix) or '..' in Path(member.name).parts:
                raise ValueError('unexpected archive path: '+member.name)
            name = member.name[len(prefix):]
            if member.isdir():
                if not (ROOT/name).is_dir() or (ROOT/name).is_symlink():
                    raise ValueError('unexpected directory: '+name)
            elif member.issym():
                if links.pop(name, None) != member.linkname:
                    raise ValueError('unexpected link: '+name)
            elif member.isfile():
                expected = regular.pop(name, None)
                if expected is None or bool(member.mode & 0o111) != bool((ROOT/name).stat().st_mode & 0o111):
                    raise ValueError('unlisted member or incorrect executable mode: '+name)
                stream = entries.extractfile(member)
                digest = hashlib.sha256()
                while block := stream.read(1024*1024):
                    digest.update(block)
                if digest.hexdigest() != expected:
                    raise ValueError('archive bytes differ: '+name)
            else:
                raise ValueError('unexpected archive member type: '+name)
    if links or regular:
        raise ValueError('archive omitted files')
    print(f'Archive readback verified {member_count} files and symlinks.')


def verify_public():
    with urllib.request.urlopen(INDEX, timeout=45) as response:
        public = response.read()
    local = (ROOT / REGISTRY / 'clyth-repo-store.json').read_bytes()
    if public != local:
        raise ValueError('public main index bytes differ from this publication')
    subprocess.run([sys.executable, '-B', ROOT / REGISTRY / 'tools/verify-registry.py', '--remote'], check=True)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    actions = parser.add_mutually_exclusive_group()
    actions.add_argument('--archive',type=Path,help='read every file and link back from the consolidated tarball')
    actions.add_argument('--public',action='store_true', help='read the public index and named GitHub release assets over HTTPS')
    actions.add_argument('--commit-files', metavar='REPO', help='write the exact Git source pathspecs, NUL-separated')
    args = parser.parse_args()
    if args.archive:
        verify_archive(args.archive)
    elif args.public:
        verify_public()
    elif args.commit_files:
        repos=json.loads((ROOT/'PUBLICATION_MANIFEST.json').read_bytes())['repositories']
        row=next((r for r in repos if r['name']==args.commit_files),None)
        if row is None:
            parser.error('unknown repository')
        sys.stdout.buffer.write(b''.join(os.fsencode(p)+b'\0' for p in row['commitFiles']))
    else:
        check_local()
