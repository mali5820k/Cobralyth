#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 Muhammad H. Ali
# SPDX-License-Identifier: MIT
"""Stage the SDK-private musl/X11 software renderer and original dependency notices."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import tarfile

HERE=Path(__file__).resolve().parent

def digest(path):
    with path.open('rb') as src:
        return hashlib.file_digest(src,'sha256').hexdigest()

def notices(archive, project, out):
    """Retain the original notices in addition to publishing the complete source material."""
    header_index={}
    with tarfile.open(archive) as tar:
        for f in tar:
            name=Path(f.name)
            if not f.isfile() or name.is_absolute() or '..' in name.parts or f.size>4*1024*1024:
                continue
            rel=Path(*name.parts[1:])
            base=name.name.upper()
            license_file=(base.startswith(('COPYING','LICENSE','COPYRIGHT','NOTICE','AUTHORS')) or 'licenses' in rel.parts)
            scoped=(project!='gcc' or len(rel.parts)<2 or rel.parts[0] in ('libgcc','libstdc++-v3'))
            if license_file and scoped and f.size<=768*1024:
                target=out/rel
                target.parent.mkdir(parents=True,exist_ok=True)
                target.write_bytes(tar.extractfile(f).read())
            elif scoped and name.suffix in ('.h','.c','.cc','.cpp','.S','.inl','.hpp'):
                prefix=tar.extractfile(f).read(12000).decode('utf-8','replace').lstrip()
                if prefix.startswith('/*'):
                    idx=prefix.find('*/')
                    if idx<0: continue
                    header=prefix[:idx+2]
                elif prefix.startswith('//'):
                    header='\n'.join(line for line in prefix.splitlines() if line.startswith('//'))[:4000]
                else: continue
                if 'copyright' in header.lower() or 'SPDX-License-Identifier' in header:
                    header_index.setdefault(header,[]).append(rel.as_posix())
    if header_index:
        (out/'source-header-notices.json').write_text(json.dumps(header_index,sort_keys=True,ensure_ascii=False)+'\n')

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    for key in ('sysroot','sources','mesa','out'):
        parser.add_argument('--'+key,required=True,type=Path)
    args=parser.parse_args()
    lock=json.loads((HERE/'inputs.json').read_bytes())
    args.out.mkdir(parents=True,exist_ok=True)
    records=[]
    for name,row in lock.items():
        upstream=row['sourceArchive']
        source=args.sources/upstream
        if not source.is_file(): source=args.sources/'origin'/name/upstream
        with source.open('rb') as f:
            if hashlib.file_digest(f,'sha512').hexdigest()!=row['sourceSha512']:raise ValueError(upstream)
        dest=args.out/'notices'/name
        dest.mkdir(parents=True,exist_ok=True); notices(source,name,dest)
        installed={}
        for unit,pin in row['libraries'].items():
            inp=args.mesa if name=='mesa' else args.sysroot/pin['path']
            if digest(inp)!=pin['sha256']:raise ValueError(f'graphics library differs: {inp}')
            target=args.out/'lib'/unit;target.parent.mkdir(exist_ok=True)
            shutil.copyfile(inp,target);os.chmod(target,0o755);installed[unit]=digest(target)
        records.append(dict(component=name,**row,installed=installed))
    (args.out/'ExternalLicenses.json').write_text(json.dumps(dict(scope='CDB desktop presentation process only',components=records),indent=2)+'\n')
if __name__=='__main__':main()
