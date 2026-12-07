# SPDX-FileCopyrightText: 2022 Muhammad H. Ali (mali5820k)
# SPDX-License-Identifier: MIT
"""Exercise the documented bootstrap from a distribution of root inputs only."""
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

def checksum(path):
    with path.open('rb') as f:
        return hashlib.file_digest(f,'sha256').hexdigest()

def verify(root,area,*,development=False,candidate=None):
    lane=Path(tempfile.mkdtemp(prefix='source-only-',dir=area))
    tree=lane/'checkout'
    tree.mkdir()
    directories=('compiler/seed-go','compiler/selfhost','compiler/bootstrap-lib','stdlib','runtime',
                 'tests/conformance','tests/release/requirements','compiler/build','compiler/cli','compiler-support',
                 'licenses/zig-embedded','third-party/rapidhash','third-party/mimalloc')
    if development:
        directories+=('compiler/development',)
    for name in directories:
        shutil.copytree(root/name,tree/name,symlinks=False,ignore=shutil.ignore_patterns('__pycache__'))
    for name in ('ExternalLicenses.json','build_bootstrapped_binary.sh','compiler/production-release.txt','LICENSE',
                 'compiler/distribution/notices/production-sdk-provenance.md',
                 'scripts/zig-c.sh','scripts/zig-c++.sh','scripts/resolve-zig.sh','scripts/audit_no_gnu_abi.sh'):
        out=tree/name
        out.parent.mkdir(parents=True,exist_ok=True)
        shutil.copy2(root/name,out)
    if development:
        notice = Path('compiler/distribution/notices/development-sdk-provenance.md')
        shutil.copy2(root/notice,tree/notice)
    if candidate and not development:
        (tree/'compiler/production-release.txt').write_text(candidate+'\n')
    inputs={}
    for file in sorted(tree.rglob('*')):
        if file.is_symlink(): raise ValueError(f'indirect bootstrap input: {file}')
        if file.is_file(): inputs[str(file.relative_to(tree))]=checksum(file)
    (lane/'source-inputs.json').write_text(json.dumps(inputs,indent=2)+'\n')
    with (lane/'build.log').open('wb') as log:
        args=[sys.executable,'-I','-B',root/'compiler/build/seal.py']
        for path in ('/usr','/bin','/lib','/lib64','/etc','/dev/urandom','/sys/devices/system/cpu'):
            if Path(path).exists():args+=['--ro',path]
        args+=['--rw','/dev/null','--rw',tree,'--',tree/'build_bootstrapped_binary.sh']
        if development:
            args+=['--development']
        subprocess.run(args,cwd=tree,stdout=log,stderr=subprocess.STDOUT,check=True)
    packages=list((tree/'dist/releases').glob('clyth-*'))
    if len(packages)!=1:
        raise ValueError(f'expected one source-built SDK, found {packages}')
    verified=packages[0]
    nested=next((tree/'.build/clean-bootstrap').glob('chain-*'))
    shutil.copy2(nested/'receipt.json',lane/'receipt.json')
    shutil.copy2(nested/'stage3.ll',lane/'stage3.ll')
    info={'enclosing_filesystem_sandbox':True,'source_files':len(inputs),'stage2':checksum(nested/'stage2'),'stage3':checksum(nested/'stage3'),
          'stage3_llvm':checksum(nested/'stage3.ll'),'release':verified.name}
    if info['stage2']!=info['stage3'] or checksum(nested/'stage2.ll')!=info['stage3_llvm']:
        raise ValueError(f'source-only generations diverged: {lane}')
    main=root/'dist/clythc'
    if development:
        pin=candidate or (root/'compiler/development/release.txt').read_text().strip()
        if verified.name!=pin:
            raise ValueError(f'development source-only build differs from pinned SDK: {lane}')
        main=root/'dist/releases'/pin/'bin/clythc'
    if candidate and not development:
        main=root/'dist/releases'/candidate/'bin/clythc'
    if candidate and not main.is_file():
        raise ValueError(f'missing installed candidate: {main}')
    if main.exists():
        current=main.resolve().parents[1]
        from distribution import tree_digest
        same=(current.name==verified.name
              and tree_digest(current,skip=('zig','bootstrap-receipt.json'))==tree_digest(verified,skip=('zig','bootstrap-receipt.json')))
        info['matches_current_assets']=same
        info['matches_current_package']=same
        if not same:
            raise ValueError(f'clean and current package identities differ, evidence: {lane}')
    (lane/'cold-result.json').write_text(json.dumps(info,indent=2)+'\n')
    shutil.rmtree(tree)
    print('Verified source-only bootstrap:',lane/'cold-result.json',flush=True)
