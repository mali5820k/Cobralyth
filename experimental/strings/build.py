# SPDX-FileCopyrightText: 2022 Muhammad H. Ali (mali5820k)
# SPDX-License-Identifier: MIT
"""Rebuild the isolated research SDKs and matched public benchmark executables."""
import argparse
import hashlib
import json
from pathlib import Path
import shutil
import subprocess

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument('output', type=Path)
parser.add_argument('--release', type=Path, required=True, help='qualified SDK root')
parser.add_argument('--sources', type=Path, required=True, help='matching selfhost source directory')
args = parser.parse_args()
out = args.output.resolve()
out.mkdir(parents=True, exist_ok=False)
release = args.release.resolve()
driver=release/'bin/clythc'
baseline=out/'production-bench'
def build(cli, source, target):
    subprocess.run([cli,'build',source,'-o',target,'--emit-llvm',target.with_suffix('.ll')],cwd=ROOT,check=True)
def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()
apps=ROOT/'benchmarks/clyth/collections.clyth'
build(driver,apps,baseline)
receipt={'sdk':release.name,'public_frontend':sha(release/'libexec/frontend'),'variants':{}}
for name, patch, bench in [('receiver','receiver-only.patch','bench'),('accepted','search.patch','bench-final')]:
    area=out/name
    sources=area/'compiler/selfhost'
    shutil.copytree(args.sources,sources)
    subprocess.run(['patch','--forward','--fuzz=0','-p1','-i',HERE/patch],check=True,cwd=area)
    cli=driver
    stages=[]
    for i in range(1,4):
        sdk=area/f'stage{i}'
        for d in ('libexec','bin'):
            (sdk/d).mkdir(parents=True)
        for f in ('lib','zig','ExternalLicenses.json'):
            (sdk/f).symlink_to(release/f)
        shutil.copy2(driver,sdk/'bin/clythc')
        for f in (release/'libexec').iterdir():
            if f.name!='frontend':
                (sdk/'libexec'/f.name).symlink_to(f)
        frontend=sdk/'libexec/frontend'
        build(cli,sources,frontend)
        cli=sdk/'bin/clythc'
        stages.append({'frontend':sha(frontend),'llvm':sha(frontend.with_suffix('.ll'))})
    if stages[1]!=stages[2]:
        raise ValueError(f'{name} failed generation convergence')
    build(cli,apps,out/bench)
    receipt['variants'][name]={'patch':sha(HERE/patch),'stages':stages,'workload':sha(out/bench)}
(out/'build.json').write_text(json.dumps(receipt,indent=2)+'\n')
