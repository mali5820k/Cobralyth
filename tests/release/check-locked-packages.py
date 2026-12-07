#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2022 Muhammad H. Ali (mali5820k)
# SPDX-License-Identifier: MIT
"""Exercise package discovery in the installed SDK against every official source release."""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess


def sha(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def main():
    opts = argparse.ArgumentParser(description=__doc__)
    opts.add_argument('--prefix', type=Path, required=True)
    opts.add_argument('--mirror', type=Path, required=True)
    opts.add_argument('--work', type=Path, required=True)
    args = opts.parse_args()
    prefix, mirror, work = (p.resolve() for p in (args.prefix, args.mirror, args.work))
    work.mkdir(parents=True, exist_ok=True)
    registry = json.loads((mirror/'qualified-packages.json').read_bytes())
    apps = {'graphics', 'cdb_gui', 'cdb_cli', 'cdb_fingerprint'}
    compiler, client = prefix/'bin/clythc', prefix/'bin/clythp'
    receipts = []
    for pkg in registry['packages']:
        name = pkg['name']
        key = f"{name}@{pkg['version']}"
        lock = mirror/pkg['portableLock']
        assert sha(lock) == pkg['lockSha256']
        subprocess.run([client, '--offline', '--registry', mirror, 'sync', lock], cwd=work, check=True)
        artifact = work/(key if name in apps else key+'.cmod')
        build = ['build'] if name in apps else ['build-module']
        build.append('@'+name)
        if name not in apps:
            build += ['--name', name]
        subprocess.run([compiler, *build, '-o', artifact], cwd=work, check=True)
        notice = Path(str(artifact)+'.licenses.json')
        components = {row['id'] for row in json.loads(notice.read_bytes())['components']}
        locked = {line.split('\t')[0] for line in lock.read_text().splitlines()[1:]}
        assert locked <= components, (key, locked-components)
        if name in apps:
            elf = subprocess.check_output(['readelf','-Wld',artifact],text=True)
            assert 'INTERP' not in elf and '(NEEDED)' not in elf, key
        else:
            assert subprocess.check_output(['ar','t',artifact],text=True).splitlines() == ['unit.o','interface.clyth','module.bind']
        receipts.append(dict(package=key, lockSha256=sha(lock), artifactSha256=sha(artifact),
                             type='static executable' if name in apps else 'native module',
                             noticeSha256=sha(notice), licensedClosure=sorted(locked)))
        (work/'compilation.json').write_text(json.dumps(receipts,indent=2)+'\n')
        print(key, flush=True)


if __name__ == '__main__':
    main()
