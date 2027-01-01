#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 Muhammad H. Ali
# SPDX-License-Identifier: MIT
"""Check the bundled source against the complete SDK. All package-manager writes use a disposable local registry."""
import argparse
import hashlib
import json
import os
import shutil
from notices import index
from pathlib import Path
import subprocess as sp
import tempfile

ROOT = Path(__file__).resolve().parents[1]
VERSION = (ROOT / 'VERSION').read_text().strip()
REPOSITORY = 'https://github.com/mali5820k/Cobralyth'


def require(condition, error):
    if not condition:
        raise SystemExit(error)


def digest(data):
    return hashlib.sha256(data).hexdigest()


def catalog():
    return json.loads((ROOT/'core/modules.json').read_bytes())


def check_sdk(sdk, work):
    index()
    library = sdk/'share/clyth/stdlib'
    compiler = sdk/'bin/clythc'
    driver = compiler.resolve(strict=True).parents[1]
    version = sp.check_output([compiler, '--version'], text=True).strip()
    require(version == 'Clyth v'+VERSION, 'Expected Clyth v'+VERSION)
    require((library/'modules.json').read_bytes()==(ROOT/'core/modules.json').read_bytes(),
            'Installed SDK uses different module pins')
    rows = catalog()
    names = [row['name'] for row in rows]
    require(sorted(names)==sorted(p.name for p in (ROOT/'modules').iterdir() if p.is_dir()),
            'Module inventory differs from core/modules.json')
    objects = work/'registry'
    env = dict(os.environ, HOME=str(work), TMPDIR=str(work))
    def pm(*args):
        sp.run([sdk/'bin/clythp','--registry',objects,*args], cwd=work, env=env,
               stdout=sp.DEVNULL, check=True)
    for name in [*names, 'clyth-stdlib']:
        core = name=='clyth-stdlib'
        rel = Path('.') if core else Path('modules')/name
        src = ROOT/'core' if core else ROOT/rel
        installed = library/rel
        local = json.loads((src/'package.json').read_bytes())
        original = (installed/'package.json').read_bytes()
        meta = json.loads(original)
        require(meta['version']==VERSION and meta['name']==name and
                local==meta and meta['repository']==REPOSITORY, 'Metadata mismatch for '+name)
        files = ['LICENSE','sources.txt',*(src/'sources.txt').read_text().splitlines(),*meta['resources']]
        package = work/name
        package.mkdir()
        (package/'package.json').write_bytes(original)
        for file in files:
            dest = package/file
            require(dest.resolve().is_relative_to(package), 'Bad package path '+file)
            dest.parent.mkdir(parents=True,exist_ok=True)
            if core and file.startswith('objects/'):
                data = (objects/file).read_bytes()
                require(hashlib.blake2b(data,digest_size=32).hexdigest()==dest.name, file)
            else:
                data = (src/file).read_bytes()
                published = (installed/file).read_bytes()
                require(data==published, f'SDK mismatch in {name}/{file}')
            dest.write_bytes(data)
        if not core:
            require((library/'compiled'/(name+'.cmod')).is_file(), 'Missing compiled module '+name)
        for side in src.rglob('*.licenses.json'):
            relpath=side.relative_to(src)
            if (package/str(relpath)[:-len('.licenses.json')]).is_file():
                shutil.copyfile(side,package/relpath)
        pm('publish',package)
    for name in [*names,'clyth-stdlib']:
        src = ROOT/'core' if name=='clyth-stdlib' else ROOT/'modules'/name
        lock = work/(name+'.lock')
        pm('lock',name,'-o',lock)
        require(lock.read_bytes()==(src/'release.lock').read_bytes(), 'Lock mismatch for '+name)
    for row in rows:
        for kind in ['source','notices']:
            data = (objects/'objects'/row[kind+'Blake2b256']).read_bytes()
            require(digest(data)==row[kind+'Sha256'], 'Changed '+kind+' for '+row['name'])
    sp.run([os.sys.executable,'-B',ROOT/'core/build-target.py','--sdk',driver,
            '--out',work/'target'],check=True,stdout=sp.DEVNULL)
    target=json.loads((work/'target/manifest.json').read_bytes())
    selected=json.loads((driver/'target-library.json').read_bytes())
    for key in ('abi','semantics','prelude','native','notices'):
        require(target[key]==selected[key], 'SDK target differs for '+key)
    print(f'Verified core, {len(names)} modules, source and notice hashes, dependency locks and target.')


def source_files():
    paths = (ROOT/'release-files.txt').read_text().splitlines()
    require(paths==sorted(set(paths)), 'Expected sorted, unique release paths')
    for rel in paths:
        file=ROOT/rel
        require(file.is_file() and file.resolve()==file and file.is_relative_to(ROOT)
                and not set(file.parts[len(ROOT.parts):]).intersection({'.git','.build','artifacts','__pycache__'}),
                'Invalid release member '+rel)
        yield rel,file
    for folder in [ROOT/'core',*(ROOT/'modules').iterdir()]:
        meta=json.loads((folder/'package.json').read_bytes())
        for key in ['package.json','LICENSE','sources.txt','release.lock',*(folder/'sources.txt').read_text().splitlines(),*meta['resources']]:
            if not key.startswith('objects/'):
                require((folder/key).relative_to(ROOT).as_posix() in paths, 'Missing release file '+key)


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--sdk',required=True,type=Path,help='installed or extracted SDK prefix')
    args=parser.parse_args()
    list(source_files())
    with tempfile.TemporaryDirectory(prefix='stdlib-') as tmp:
        check_sdk(args.sdk.resolve(),Path(tmp))
