# SPDX-FileCopyrightText: 2022 Muhammad H. Ali (mali5820k)
# SPDX-License-Identifier: MIT
"""Materialize a relocatable compiler, validate its public CLI, publish atomically."""
from pathlib import Path
import hashlib
import fcntl
import json
import os
import shutil
import subprocess
from notices import stage as stage_notices

SDK_RECEIPT = 'CLYTH_TOOLCHAIN_REPAIRS.txt'
SDK_REPAIRS = 'Zig 0.16.0; Clyth bounded strnlen repair 1\n'


def stage_sdk(source, dest, pool):
    # A private stage must survive unlinking every bootstrap input. Hard links
    # to an already published, byte-verified SDK satisfy that requirement and
    # avoid a second workspace-sized copy. Never rewrite a shared inode.
    entries = sorted(pool.iterdir()) if pool.is_dir() else []
    if entries:
        source_id = tree_digest(source, skip=(SDK_RECEIPT,))
        for entry in entries:
            receipt = entry / SDK_RECEIPT
            if (entry.is_symlink() or not receipt.is_file()
                    or receipt.read_text() != SDK_REPAIRS
                    or entry.stat().st_dev != dest.parent.stat().st_dev):
                continue
            if (tree_digest(entry) == entry.name
                    and tree_digest(entry, skip=(SDK_RECEIPT,)) == source_id):
                shutil.copytree(entry, dest, symlinks=True, copy_function=os.link)
                return
    subprocess.run(['cp', '-a', '--reflink=auto', str(source), str(dest)], check=True)
    (dest / SDK_RECEIPT).write_text(SDK_REPAIRS)


def materialize(root, prefix, frontend, platform, library, zig, *, standalone, allocator=None, development=False):
    for name in ('bin','lib','libexec'):
        (prefix/name).mkdir(parents=True,exist_ok=True)
    driver = 'compiler/development/cli/clythc' if development else 'compiler/cli/clythc'
    shutil.copy2(root/driver,prefix/'bin/clythc')
    for name in ('resolve-zig.sh','zig-c.sh','zig-c++.sh','audit_no_gnu_abi.sh'):
        shutil.copy2(root/'scripts'/name,prefix/'libexec'/name)
    shutil.copyfile(platform,prefix/'lib/platform.o')
    shutil.copyfile(library,prefix/'lib/standard.o')
    if allocator is not None:
        shutil.copyfile(allocator,prefix/'lib/allocator.o')
    shutil.copy2(frontend,prefix/'libexec/frontend')
    shutil.copy2(root/'compiler/build/diagnostics.py',prefix/'libexec/diagnostics.py')
    stage_notices(root,prefix,zig)
    shutil.copy2(root/'compiler/build/notices.py',prefix/'libexec/notices.py')
    arch=os.uname().machine
    sdk=prefix/'zig'/f'{arch}-linux'/f'zig-{arch}-linux-0.16.0'
    sdk.parent.mkdir(parents=True)
    if standalone:
        stage_sdk(zig.parent, sdk, root/'dist/toolchains')
        shutil.copy2(root/'LICENSE',prefix/'LICENSE')
        (prefix/'licenses').mkdir(exist_ok=True)
        shutil.copy2(root/'stdlib/collections/licenses/BOOST-LICENSE.txt',prefix/'licenses/BOOST-LICENSE.txt')
        # The content-addressed SDK has its own notice. Optional package notices
        # evolve independently and are included by the distribution packager.
        notice = 'development-sdk-provenance.md' if development else 'production-sdk-provenance.md'
        shutil.copy2(root/'compiler/distribution/notices'/notice,prefix/'THIRD_PARTY_PROVENANCE.md')
        shutil.copytree(root/'licenses/zig-embedded',prefix/'licenses/zig-embedded')
        shutil.copy2(root/'third-party/rapidhash/LICENSE',prefix/'licenses/rapidhash-LICENSE')
        shutil.copy2(root/'stdlib/collections/licenses/CC-LICENSE',prefix/'licenses/CC-LICENSE')
        for item in prefix.rglob('*'):
            if item.is_symlink() and not item.resolve().is_relative_to(prefix.resolve()):
                raise ValueError(f'external distribution link: {item}')
    else:
        sdk.symlink_to(zig.parent,target_is_directory=True)
    return prefix/'bin/clythc'

def tree_digest(folder, *, skip=()):
    digest=hashlib.sha256()
    for path in sorted(folder.rglob('*')):
        rel=path.relative_to(folder)
        if rel.parts[0] in skip:
            continue
        if path.is_symlink():
            stamp='link '+os.readlink(path)
        elif path.is_file():
            with path.open('rb') as source:
                stamp=f'{path.stat().st_mode & 0o111}:{hashlib.file_digest(source,"sha256").hexdigest()}'
        else:
            continue
        digest.update((str(rel)+'\0'+stamp+'\0').encode())
    return digest.hexdigest()

def publish(root, staged, receipt, verify, *, select=True):
    dist=root/'dist'
    releases=dist/'releases'
    releases.mkdir(parents=True,exist_ok=True)
    pool=dist/'toolchains'
    pool.mkdir(exist_ok=True)
    arch=os.uname().machine
    sdk_rel=Path('zig')/f'{arch}-linux'/f'zig-{arch}-linux-0.16.0'
    sdk=staged/sdk_rel
    sdk_hash=tree_digest(sdk)
    package_hash=tree_digest(staged,skip=('zig',))
    tag=hashlib.sha256((sdk_hash+package_hash).encode()).hexdigest()
    target=releases/('clyth-v1.0.0-'+tag)
    shared=pool/sdk_hash
    public=dist/'clythc'
    with (root/'.build/clean-bootstrap/publish.lock').open('a+b') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX)
        if public.exists() and not public.is_symlink():
            raise RuntimeError('existing dist/clythc is not a release pointer')
        if shared.exists():
            if tree_digest(shared)!=sdk_hash:
                raise RuntimeError('previously published SDK has changed')
            shutil.rmtree(sdk)
        else:
            os.rename(sdk,shared)
        sdk.symlink_to(os.path.relpath(shared,(target/sdk_rel).parent),target_is_directory=True)
        if target.exists():
            if (target/sdk_rel).resolve()!=shared.resolve() or tree_digest(target,skip=('zig','bootstrap-receipt.json'))!=package_hash:
                raise RuntimeError('previously published compiler has changed')
            shutil.rmtree(staged)
        else:
            shutil.copy2(receipt,staged/'bootstrap-receipt.json')
            os.rename(staged,target)
        verify(target,shared)
        if not select:
            return target/'bin/clythc'
        link=dist/('.clythc-'+str(os.getpid()))
        try:
            link.symlink_to(target.relative_to(dist)/'bin/clythc')
            os.replace(link,public)
        finally:
            link.unlink(missing_ok=True)
    return public
