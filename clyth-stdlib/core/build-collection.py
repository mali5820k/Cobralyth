#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 Muhammad H. Ali
# SPDX-License-Identifier: MIT
"""Create one relocatable release from an approved target and pinned source archives."""
import argparse
import gzip
import hashlib
import io
import json
from pathlib import Path
import tarfile
import zipfile
import subprocess
import sys

root = Path(__file__).resolve().parent
ap = argparse.ArgumentParser(description=__doc__)
ap.add_argument('--registry',type=Path,required=True,help='local exported registry directory')
ap.add_argument('--release',type=Path,required=True,help='output of build-release.py')
a = ap.parse_args()
manifest = json.loads((root/'package.json').read_bytes())
version = manifest['version']
entries = {}
def include(name,data):
    p = Path(name)
    if p.is_absolute() or '..' in p.parts or str(p)!=name or name in entries:
        raise ValueError(name)
    entries[name] = data
with zipfile.ZipFile(a.release/'clyth-stdlib.zip') as z:
    for name in z.namelist():
        include('core/'+name,z.read(name))
include('core/sources.txt.licenses.json',(root/'sources.txt.licenses.json').read_bytes())
if json.loads(entries['core/package.json'])!=manifest:
    raise ValueError('core archive differs from package metadata')
with tarfile.open(next(a.release.glob('clyth-stdlib-*-target.tar.gz'))) as tar:
    for f in tar:
        if not f.isfile() or not f.name.startswith('target/'):
            raise ValueError(f.name)
        include(f.name,tar.extractfile(f).read())
target = json.loads(entries['target/manifest.json'])
for key in ('native','prelude','notices'):
    if hashlib.sha256(entries['target/'+key]).hexdigest()!=target[key]:
        raise ValueError(key)
if target['version']!=version or entries['target/prelude']!=b'\n'.join(entries['core/'+f] for f in entries['core/sources.txt'].decode().splitlines()):
    raise ValueError('target does not implement this version')
rows = json.loads((a.registry/'clyth-repo-store.json').read_bytes())['packages']
by_name = {r['name']: r for r in rows}
pins = json.loads(entries['core/modules.json'])
subprocess.run([sys.executable,'-B',root/'scripts/pack-modules.py','--check'],check=True)
for item in pins:
    row = by_name[item['name']]
    for key in ('version','dependencies','sourceBlake2b256','noticesBlake2b256'):
        if row[key]!=item[key]:
            raise ValueError('changed pin for '+item['name'])
    for key in ('source','notices'):
        digest = item[key+'Blake2b256']
        if len(digest)!=64 or not all(c in '0123456789abcdef' for c in digest):
            raise ValueError('invalid digest')
        data = (a.registry/'objects'/digest).read_bytes()
        if entries['core/objects/'+digest]!=data or hashlib.blake2b(data,digest_size=32).hexdigest()!=digest or hashlib.sha256(data).hexdigest()!=item[key+'Sha256']:
            raise ValueError('changed bytes for '+item['name'])
pin = hashlib.sha256(entries['target/manifest.json']).hexdigest()
include('target-manifest.sha256',(pin+'  target/manifest.json\n').encode())
include('README.md',entries['core/README.md'])
include('collection.json',(json.dumps(dict(version=version,target=target['target'],compiler=manifest['compiler'],modules=pins,manifestSha256=pin),indent=2,sort_keys=True)+'\n').encode())
include('SHA256SUMS',''.join(hashlib.sha256(data).hexdigest()+'  '+k+'\n' for k,data in sorted(entries.items())).encode())
dest = a.release/('clyth-stdlib-'+target['target']+'-complete.tar.gz')
with dest.open('wb') as f,gzip.GzipFile(filename='',fileobj=f,mode='wb',mtime=0) as gz,tarfile.open(fileobj=gz,mode='w') as tar:
    for key,data in sorted(entries.items()):
        info=tarfile.TarInfo('clyth-stdlib/'+key)
        info.mode=0o644
        info.size=len(data)
        tar.addfile(info,io.BytesIO(data))
(a.release/'SHA256SUMS').write_text(''.join(hashlib.sha256(f.read_bytes()).hexdigest()+'  '+f.name+'\n' for f in sorted(a.release.iterdir()) if f.name!='SHA256SUMS'))
print(dest)
