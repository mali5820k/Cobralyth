#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 Muhammad H. Ali
# SPDX-License-Identifier: MIT
"""Derive the repository notice index from unchanged canonical module records."""
from pathlib import Path
import hashlib
import json
import sys

ROOT = Path(__file__).resolve().parents[1]


def index(check=True):
    entries = []
    for source in [ROOT/'core', *sorted((ROOT/'modules').iterdir())]:
        rel = source.relative_to(ROOT).as_posix()
        record = (source/'ExternalLicenses.json').read_bytes()
        data = json.loads(record)
        entries.append(dict(module=source.name, metadata=rel+'/ExternalLicenses.json',
                            notices=rel+'/ExternalLicenses.md', sha256=hashlib.sha256(record).hexdigest(),
                            components=[row['id'] for row in data['components']]))
        if not (source/'ExternalLicenses.md').is_file():
            raise ValueError('Missing readable notices in '+rel)
    rows = ['# External licenses', '', 'The original texts, copyrights, upstream versions and implementation notes remain with their modules. A component can appear in more than one module. Zero means the module declares no external components.', '',
            '| Directory | External components | Records | Notices |', '|---|---:|---|---|']
    for row in entries:
        rows.append('| {module} | {n} | [JSON]({metadata}) | [Text]({notices}) |'.format(n=len(row['components']),**row))
    files = {'ExternalLicenses.json':json.dumps(dict(indexVersion=1,modules=entries),indent=2)+'\n',
             'ExternalLicenses.md':'\n'.join(rows)+'\n'}
    for name,contents in files.items():
        if not check:
            (ROOT/name).write_text(contents)
        elif (ROOT/name).read_text()!=contents:
            raise SystemExit('Refresh '+name+' with python3 -B tools/notices.py')


if __name__=='__main__':
    index('--check' in sys.argv)
