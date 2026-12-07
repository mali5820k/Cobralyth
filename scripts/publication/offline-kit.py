#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 Muhammad H. Ali
# SPDX-License-Identifier: MIT
"""Package the registry maintainer's verified source mirror for offline installation."""
import argparse
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[3]


def build(args):
    workspace=args.workspace.resolve()
    central=workspace/'clythp-public-registry'
    settings=json.loads((central/'qualified-packages.json').read_bytes())
    name='clyth-source-packages-1.0.0-'+str(settings['packagingRevision'])
    out=(args.out or workspace/'Cobralyth/artifacts/v1.0.0'/(name+'.tar.gz')).resolve()
    out.parent.mkdir(exist_ok=True,parents=True)
    with tempfile.TemporaryDirectory(dir=out.parent) as scratch:
        mirror=Path(scratch)/name
        if args.prepared_mirror:
            shutil.copytree(args.prepared_mirror,mirror)
        else:
            cli=shutil.which('clythp')
            if not cli:
                raise SystemExit('Install the Clyth SDK and add clythp to PATH.')
            subprocess.run([sys.executable,'-B',central/'tools/stage-official-packages.py',
                            '--workspace',workspace,'--cli',cli,'--mirror',mirror],check=True)
        subprocess.run(['sha256sum','--strict','--quiet','-c','SHA256SUMS'],cwd=mirror,check=True)
        index=json.loads((central/'clyth-repo-store.json').read_bytes())
        local=json.loads((mirror/'clyth-repo-store.json').read_bytes())
        fields=('name','version','sourceSha256','noticesSha256','sourceBlake2b256','noticesBlake2b256','lockSha256')
        def identities(rows):
            return sorted(tuple(row[field] for field in fields) for row in rows)
        if identities(local['packages'])!=identities(index['packages']):
            raise ValueError('mirror is from a different registry publication')
        additions=[]
        example=mirror/'examples/route.clyth'
        example.parent.mkdir(exist_ok=True)
        shutil.copyfile(workspace/'Cobralyth/examples/http-route/main.clyth',example)
        additions.append(example)
        for row in index['supplementalArtifacts']:
            filename=row['archive'].rsplit('/',1)[-1].removesuffix('.tar.gz')+'.provenance.json'
            receipt=mirror/'supplements'/filename
            shutil.copyfile(workspace/row['repositoryName']/'artifacts'/('v'+row['version'])/filename,receipt)
            additions.append(receipt)
        with (mirror/'SHA256SUMS').open('a') as inventory:
            for path in sorted(additions):
                inventory.write(hashlib.sha256(path.read_bytes()).hexdigest()+'  '+path.relative_to(mirror).as_posix()+'\n')
        subprocess.run([Path(__file__).with_name('reproducible-archive.sh'),mirror,out],check=True)


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--workspace',type=Path,default=ROOT)
    parser.add_argument('--out',type=Path)
    parser.add_argument('--prepared-mirror',type=Path,help='reuse the checked output of the registry staging command')
    build(parser.parse_args())
