#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 Muhammad H. Ali
# SPDX-License-Identifier: MIT
"""Emit attribution addenda for byte-preserved native release archives."""
from pathlib import Path
import json
p=Path(__file__).resolve().parents[3]
d=json.loads((p/'clythp-public-registry/clyth-repo-store.json').read_bytes())
for r in d['supplementalArtifacts']:
    repo=p/r['repositoryName']
    tag='v'+r['version']
    root=repo/'release-sources'/tag if (repo/'release-sources'/tag).is_dir() else repo
    name=r['archive'].rsplit('/',1)[-1]
    doc={'schemaVersion':1,'archive':name,'sha256':r['sha256'],'blake2b256':r['blake2b256'],'releaseTag':tag,
         'originalClythPublicationLicense':(root/'LICENSE').read_text(),
         'scope':'Release attribution addendum. The qualified archive retains its original source, binary, copyright and license notices.',
         'sourceProvenance':(root/'UPSTREAM_PROVENANCE.md').read_text(),
         'records':json.loads((root/'ExternalLicenses.json').read_bytes())}
    (repo/'artifacts'/tag/(name.removesuffix('.tar.gz')+'.provenance.json')).write_text(json.dumps(doc,indent=2,sort_keys=True)+'\n')
