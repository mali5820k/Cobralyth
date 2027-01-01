# SPDX-FileCopyrightText: 2026 Muhammad H. Ali
# SPDX-License-Identifier: MIT
"""Create a local development ZIP and notice companion for one module."""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import tempfile


def build(root):
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--cli',type=Path,required=True,help='path to clythp')
    ap.add_argument('--out',type=Path,required=True,help='new local output directory')
    args = ap.parse_args()
    cli = args.cli.absolute()
    out = args.out.absolute()
    out.parent.mkdir(parents=True,exist_ok=True)
    if out.exists():
        ap.error('choose a fresh output directory')
    with tempfile.TemporaryDirectory(dir=out.parent) as temp:
        catalog = Path(temp)/'registry'
        for command in [['publish',root],['export','.']]:
            subprocess.run([cli,'--registry',catalog,*command],cwd=temp,check=True)
        row, = json.loads((catalog/'clyth-repo-store.json').read_bytes())['packages']
        if row['name'] != root.name:
            raise ValueError('module directory differs from import')
        stage = Path(temp)/'stage'
        stage.mkdir()
        for key,suffix in [('source','.zip'),('notices','.licenses.json')]:
            data = (catalog/row[key]).read_bytes()
            if hashlib.blake2b(data,digest_size=32).hexdigest() != row[key+'Blake2b256']:
                raise ValueError('unexpected '+key+' digest')
            (stage/(root.name+suffix)).write_bytes(data)
        sums = ''.join(hashlib.sha256(p.read_bytes()).hexdigest()+'  '+p.name+'\n' for p in sorted(stage.iterdir()))
        (stage/'SHA256SUMS').write_text(sums)
        stage.rename(out)
