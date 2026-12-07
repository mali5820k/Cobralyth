# SPDX-FileCopyrightText: 2022 Muhammad H. Ali (mali5820k)
# SPDX-License-Identifier: MIT
"""Recover the exact private Clyth source used for a measured SDK, with content hashes."""
import argparse
import gzip
import hashlib
import io
import json
import shutil
import tarfile
from pathlib import Path
from measure import OUT, SDK, ROOT, WORK, CANDIDATES, run, sha

LANES=(*CANDIDATES,'column-scoped','column-scoped-outline','column-scoped-project')
def digest(data):
    return hashlib.sha256(data).hexdigest()

def save(dest,lanes_to_save):
    shared={};lanes={}
    registry={c['id']:c for c in json.loads((ROOT/'ExternalLicenses.json').read_bytes())['components']}
    for lane in lanes_to_save:
        sdk=WORK/(lane+'-sdk');base=sdk/'inputs'
        files={}
        for src in [base/'prelude.c',*(base/'compiler').glob('*.clyth'),base/'compiler/sources.txt']:
            data=src.read_bytes();key=digest(data);shared[key]=data
            files[src.relative_to(base).as_posix()]=key
        app=WORK/(lane+'-legacy.licenses.json')
        components={c['id']:c for c in json.loads(app.read_bytes())['components']}
        for name in ('cc','tables-boost-unordered'):
            original=registry[name];out=components[name]
            for k in ('spdx','revision','credits','licenseFiles'):
                assert out[k]==original[k],(name,k)
        lanes[lane]=dict(files=files,frontend=sha(sdk/'libexec/frontend'),platform=sha(sdk/'lib/platform.o'),applicationNotices=sha(app))
    tarbytes=io.BytesIO()
    with tarfile.open(mode='w',fileobj=tarbytes) as tar:
        for name,data in sorted(shared.items()):
            info=tarfile.TarInfo(name);info.size=len(data);tar.addfile(info,io.BytesIO(data))
    compressed=gzip.compress(tarbytes.getvalue(),mtime=0)
    with (dest/'source.tar.gz').open('xb') as f:f.write(compressed)
    with (dest/'source.json').open('x') as f:json.dump(dict(base=SDK.name,archiveSHA256=digest(compressed),publicCLI=sha(SDK/'bin/clythc'),sdk=lanes),f,sort_keys=True,indent=2)

def restore(dest,lane,output):
    record=json.loads((dest/'source.json').read_bytes())
    if record['base']!=SDK.name or record['publicCLI']!=sha(SDK/'bin/clythc'):raise ValueError('release mismatch')
    if output.exists() or not output.resolve().is_relative_to((ROOT/'.build').resolve()):raise ValueError('supply a new private .build directory')
    archive=dest/'source.tar.gz'
    if sha(archive)!=record['archiveSHA256']:raise ValueError('archive digest mismatch')
    row=record['sdk'][lane]
    for name in ('bin','libexec','lib'):shutil.copytree(SDK/name,output/name)
    for name in ('ExternalLicenses.json','THIRD_PARTY_PROVENANCE.md','LICENSE','licenses','zig'):(output/name).symlink_to(SDK/name)
    inp=output/'inputs';(inp/'compiler').mkdir(parents=True)
    with tarfile.open(archive) as tar:
        for name,expected in row['files'].items():
            path=Path(name)
            if path.is_absolute() or '..' in path.parts:raise ValueError(name)
            data=tar.extractfile(expected).read()
            if digest(data)!=expected:raise ValueError(name)
            (inp/name).write_bytes(data)
    cc=SDK/'libexec/zig-c.sh'
    run(cc,'-g0','-ffunction-sections','-fdata-sections','-DCLYTH_TYPED_EXCEPTIONS','-include',inp/'prelude.c','-c',ROOT/'runtime/seed-platform.c','-o',output/'lib/platform.o')
    ir=inp/'compiler.ll';run(SDK/'bin/clythc','emit-llvm',inp/'compiler','-o',ir)
    run(cc,ir,*(output/'lib'/n for n in ('platform.o','standard.o','allocator.o')),'-g0','-s','-Wno-override-module','-Wl,--gc-sections','-o',output/'libexec/frontend')
    assert row['frontend']==sha(output/'libexec/frontend') and row['platform']==sha(output/'lib/platform.o')
    print(lane,row['frontend'])
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--out',type=Path,default=OUT);p.add_argument('--lanes',nargs='+',default=LANES)
    group=p.add_mutually_exclusive_group(required=True);group.add_argument('--save',action='store_true');group.add_argument('--restore',nargs=2,metavar=('LANE','NEW_DIRECTORY'))
    a=p.parse_args()
    if a.save:save(a.out,a.lanes)
    else:restore(a.out,a.restore[0],Path(a.restore[1]).resolve())
