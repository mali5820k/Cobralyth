# SPDX-FileCopyrightText: 2026 Muhammad H. Ali
# SPDX-License-Identifier: MIT
"""Derive the readable notices and the source companion from ExternalLicenses.json."""
from pathlib import Path
import argparse, hashlib, json
root=Path(__file__).resolve().parents[1]
parser=argparse.ArgumentParser()
parser.add_argument('--check',action='store_true')
args=parser.parse_args()
pkg=json.loads((root/'package.json').read_bytes())
data=json.loads((root/'ExternalLicenses.json').read_bytes())
entries=[data['projectLicense'], *data['components']]
if entries[0]['id']!=pkg['name']+'@'+pkg['version'] or entries[0]['spdx']!=pkg['license']:
    raise SystemExit("Package identity does not match licensing metadata")
lines=['# License records','', 'See [implementation provenance](UPSTREAM_PROVENANCE.md) for scope and test references.', '']
for item in entries:
    lines.extend(['## '+item['id'], '',item['spdx'],'',*item['credits'],''])
    if item.get('pinnedSourceUrl'):
        lines.extend(['[Upstream revision]('+item['pinnedSourceUrl']+')','',*item['implementationSections'],''])
    for notice in item['licenseFiles']:
        path=notice['path']
        raw=(root/path).read_bytes()
        if raw!=notice['text'].encode() or hashlib.sha256(raw).hexdigest()!=notice['sha256']:
            raise SystemExit('Unexpected change in '+path)
        lines.extend(['['+path+']('+path+')','','~~~text',raw.decode().rstrip('\n'),'~~~',''])
for path,s in [('ExternalLicenses.md','\n'.join(lines)),('sources.txt.licenses.json',json.dumps(dict(components=entries,schemaVersion=1),indent=2,sort_keys=True)+'\n')]:
    if args.check:
        if (root/path).read_bytes()!=s.encode():raise SystemExit('Regenerate '+path)
    else:(root/path).write_text(s)
