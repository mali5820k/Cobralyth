# SPDX-FileCopyrightText: 2022 Muhammad H. Ali (mali5820k)
# SPDX-License-Identifier: MIT
"""Prepare pinned, benchmark-only source dependencies separately from measurement."""
import hashlib
import importlib.util
import io
import sys
import tarfile
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
WORK = ROOT / '.build/clone-locality'
STUDY = ROOT / 'experimental/table-study'
ABSL = '255c84dadd029fd8ad25c5efb5933e47beaa00c7'
ABSL_SHA = '87e91fb785a2d0233f4599317afd576b7736e6732d557bdcdfdc11990bd333ef'
sys.path.insert(0,str(STUDY))
import controls

def extract(content, root_name, destination):
    with tarfile.open(fileobj=io.BytesIO(content),mode='r:gz') as archive:
        for entry in archive:
            path=Path(entry.name)
            if path.parts[0]!=root_name or '..' in path.parts or path.is_absolute():
                raise ValueError(entry.name)
            if entry.isfile():
                target=destination/path
                target.parent.mkdir(parents=True,exist_ok=True)
                target.write_bytes(archive.extractfile(entry).read())

def main():
    controls.prepare()
    upstream=controls.SRC
    WORK.mkdir(parents=True,exist_ok=True)
    archive=upstream/'emhash.tar.gz'
    assert hashlib.sha256(archive.read_bytes()).hexdigest()==controls.EMHASH_SHA
    extract(archive.read_bytes(),'emhash-'+controls.EMILIB,WORK)
    source=WORK/'abseil.tar.gz'
    data=source.read_bytes() if source.is_file() else urllib.request.urlopen(
        'https://codeload.github.com/abseil/abseil-cpp/tar.gz/'+ABSL,timeout=60).read()
    if hashlib.sha256(data).hexdigest()!=ABSL_SHA:raise ValueError('Abseil source digest mismatch')
    if not source.is_file():source.write_bytes(data)
    extract(data,'abseil-cpp-'+ABSL,WORK)
    # Recreate only the original raw scalar key inputs with their pinned RNG.
    spec=importlib.util.spec_from_file_location('scalar_inputs',STUDY/'run.py')
    mod=importlib.util.module_from_spec(spec);spec.loader.exec_module(mod)
    base=ROOT/'.build/storage-proof/storage-projection-confirm-20261128'
    if not (base/'same-home-folded-512/keys.bin').is_file():
        base.mkdir(parents=True,exist_ok=True)
        mod.inputs(base)
    print('Pinned Abseil, emhash, emilib2, unordered_dense and scalar inputs ready.')
    print('Boost 1.90 headers must be available under .build/http-portfolio/deps/usr/include/boost.')

if __name__=='__main__':main()
