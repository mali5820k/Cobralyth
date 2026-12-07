#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2022 Muhammad H. Ali (mali5820k)
# SPDX-License-Identifier: MIT
"""Build a verified, locally installed source closure with the sealed SDK driver."""
import hashlib
import os
from pathlib import Path
import subprocess
import sys
import tempfile


def options(arguments):
    remaining = []
    selected = {}
    skip = False
    args = iter(arguments)
    for arg in args:
        if arg == '--no-packages':
            skip = True
        elif arg in ('--package-dir', '--package-lock'):
            if arg in selected:
                raise ValueError(f'duplicate option {arg}')
            value = next(args, None)
            if not value:
                raise ValueError(f'{arg} requires a path')
            selected[arg] = Path(value).absolute()
        else:
            remaining.append(arg)
    if skip and selected:
        raise ValueError('--no-packages conflicts with package selection')
    return remaining, selected, skip


def build(compiler, client, action, source, arguments):
    args, selected, skip = options(arguments)
    if skip:
        os.execv(compiler, [compiler, action, source, *args])
    store = selected.get('--package-dir', Path.cwd() / '.clythp').resolve()
    lock = selected.get('--package-lock', Path.cwd() / 'clyth.lock')
    if '--package-lock' not in selected and not lock.exists() and not lock.is_symlink():
        lock = store / 'current/lock'
    if not lock.is_file():
        raise ValueError(f'missing lock {lock}; run clythp lock and sync in the project directory')
    data = lock.read_bytes()
    snapshot = store / 'releases' / hashlib.blake2b(data, digest_size=32).hexdigest()
    # Never publish an executable, LLVM listing or notice over an installed source or the lock.
    for i, arg in enumerate(args[:-1]):
        if arg in ('-o', '--emit-llvm'):
            output = Path(args[i + 1]).resolve()
            for target in (output, Path(str(output) + '.licenses.json').resolve()):
                if target == lock.resolve() or target.is_relative_to(store):
                    raise ValueError(f'output would overwrite package inputs: {target}')
    area = Path.cwd() / '.build/clyth-packages'
    area.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=area) as scratch:
        work = Path(scratch)
        frozen = work / 'clyth.lock'
        frozen.write_bytes(data)
        # The native client checks version ranges, archives, notices, every installed
        # source and the canonical closure. Verification never updates current.
        subprocess.run([client, 'verify', frozen, '--dest', store], check=True, stdout=subprocess.DEVNULL)
        rows = [line.split('\t') for line in data.decode().split('\n')[1:-1]]
        packages = {row[0].split('@')[0]: snapshot / row[0] for row in rows}
        if source.startswith('@'):
            name = source[1:]
            if name not in packages:
                raise ValueError(f'{source} is absent from {lock}')
            source = str(packages[name])
        entry = Path(source).resolve()
        if entry.is_relative_to(store):
            if not entry.is_relative_to(snapshot):
                raise ValueError(f'selected source is outside the locked installation: {entry}')
            source = str(entry)
        unit = next((name for name, path in packages.items() if path == entry), None)
        # Each module receives only its own transitive dependencies. Passing all
        # earlier rows would bind unrelated siblings into the module identity.
        closures = {}
        for row in rows:
            name = row[0].split('@')[0]
            needed = set()
            for spec in ([] if row[3] == '-' else row[3].split(',')):
                dep = spec.split('@')[0]
                needed.update(closures[dep])
                needed.add(dep)
            closures[name] = needed
        included = closures[unit] if unit else packages.keys()
        bindings = {}
        for name, path in packages.items():
            if name not in included:
                continue
            flags = [item for dep, pair in bindings.items() if dep in closures[name] for item in pair]
            module = work / (name + '.cmod')
            subprocess.run([compiler, 'build-module', path, '--name', name, *flags, '-o', module], check=True)
            bindings[name] = ('--module', f'{name}={module}')
        flags = [item for pair in bindings.values() for item in pair]
        subprocess.run([compiler, action, source, *args, *flags], check=True)


if __name__ == '__main__':
    try:
        build(*sys.argv[1:5], sys.argv[5:])
    except subprocess.CalledProcessError as error:
        sys.exit(error.returncode if error.returncode > 0 else 128 - error.returncode)
    except (OSError, ValueError) as error:
        sys.exit(f'clythc: {error}')
