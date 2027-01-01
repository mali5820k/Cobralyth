#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2022 Muhammad H. Ali (mali5820k)
# SPDX-License-Identifier: MIT
"""Produce a scoped OpenSSL notice and accompanying original source notices."""
import argparse
import gzip
import hashlib
import json
from pathlib import Path
import tarfile

ROOT=Path(__file__).resolve().parents[3]


def notices(output, record=None):
    record=record or next(r for r in json.loads((ROOT/'ExternalLicenses.json').read_bytes())['components']
                if r['id']=='openssl')
    pin=record['vendoredFiles'][0]
    source=ROOT/pin['path']
    with source.open('rb') as handle:
        if hashlib.file_digest(handle,'sha256').hexdigest()!=pin['sha256']:
            raise ValueError('unexpected OpenSSL source revision')
    output.mkdir(exist_ok=True,parents=True)
    # Preserve complete source-level notices verbatim, including nested code
    # and generated assembly inputs; leave test certificates and test vectors
    # out of runtime materials. No OpenSSL C source is compiled from this file.
    archive=output/'openssl-original-notices.tar.gz'
    segments={'crypto','ssl','providers','include','engines','external','Configurations','util','ms'}
    with tarfile.open(source) as stock, archive.open('wb') as sink, gzip.GzipFile(fileobj=sink,mode='wb',filename='',mtime=0) as gz:
        with tarfile.open(fileobj=gz,mode='w',format=tarfile.GNU_FORMAT) as dst:
            for member in sorted(stock,key=lambda m:m.name):
                path=Path(member.name)
                if not member.isfile() or len(path.parts)<2:
                    continue
                if path.parts[1] not in segments and len(path.parts)!=2 and not any(x in path.name.lower() for x in ['license','notice','copyright','acknowledg','authors']):
                    continue
                member.uid=member.gid=member.mtime=0
                member.uname=member.gname=''
                dst.addfile(member,stock.extractfile(member))
    (output/'openssl.json').write_text(json.dumps(dict(schemaVersion=1,components=[record]),sort_keys=True,indent=2)+'\n')
    (output/'SHA256SUMS').write_text(''.join(f'{hashlib.sha256(p.read_bytes()).hexdigest()}  {p.name}\n'
                                             for p in [archive,output/'openssl.json']))

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('output',type=Path)
    notices(p.parse_args().output)
