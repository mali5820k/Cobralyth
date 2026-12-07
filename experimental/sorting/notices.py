# SPDX-FileCopyrightText: 2022 Muhammad H. Ali (mali5820k)
# SPDX-License-Identifier: MIT
"""Attach applicable experimental notices to local sorting experiment binaries."""
import hashlib
import json
from pathlib import Path
import sys
from measure import compiler

ROOT=Path(__file__).resolve().parents[2]
REGISTRY=json.loads((ROOT/'ExternalLicenses.json').read_bytes())
def attach(exe, native):
    companion=exe.with_name(exe.name+'.licenses.json')
    # The public SDK emits its baseline notices on each Clyth build. An
    # instrumented relink uses the exact same SDK objects and obligations.
    if not native and not companion.exists():
        base=compiler().parents[1]/'ExternalLicenses.json'
    else:
        base=companion
    bundle=json.loads(base.read_bytes()) if base.exists() else {'schemaVersion':1,'components':[]}
    ids={'sort-rust-core','sort-glidesort'} if not native else {'sort-rust-core','sort-glidesort','sort-libstdcxx','sort-quadsort'}
    keep=[r for r in bundle['components'] if r['id'] not in ids]
    for r in REGISTRY['components']:
        if r['id'] not in ids:continue
        for f in r['licenseFiles']:
            data=(ROOT/f['path']).read_bytes()
            assert f['text'].encode()==data and hashlib.sha256(data).hexdigest()==f['sha256']
        keep.append({k:r[k] for k in ('id','credits','revision','upstream','spdx','licenseFiles')})
    assert ids<={r['id'] for r in keep}
    bundle['components']=sorted(keep,key=lambda r:r['id'])
    companion.write_text(json.dumps(bundle,sort_keys=True,indent=2)+'\n')
if __name__=='__main__':
    attach(Path(sys.argv[2]),sys.argv[1]=='native')
