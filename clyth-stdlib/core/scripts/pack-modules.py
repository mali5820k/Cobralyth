#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 Muhammad H. Ali
# SPDX-License-Identifier: MIT
"""Verify module sources/companions and assemble one deterministic offline store."""
import argparse
import hashlib
import json
from pathlib import Path
import tempfile

root = Path(__file__).resolve().parents[1]
parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument('--registry', type=Path, help='exported local registry with objects/')
parser.add_argument('--check', action='store_true', help='verify the extracted offline objects')
args = parser.parse_args()
if args.check == bool(args.registry):
    parser.error('choose --check or --registry DIRECTORY')
rows = json.loads((root/'modules.json').read_bytes())
names = {r['name']+'@'+r['version'] for r in rows}
if len({r['name'] for r in rows})!=len(rows) or any(not set(r['dependencies'])<=names for r in rows):
    parser.error('duplicate library or unsatisfied dependency')
inventory = {}
for row in rows:
    for key in ('source','notices'):
        digest = row[key+'Blake2b256']
        if len(digest)!=64 or not all(c in '0123456789abcdef' for c in digest):
            parser.error('invalid module pin')
        inventory[digest] = row[key+'Sha256']

def verify(digest, data):
    if hashlib.blake2b(data,digest_size=32).hexdigest()!=digest or hashlib.sha256(data).hexdigest()!=inventory[digest]:
        parser.error('changed module object '+digest)

output = root/'objects'
if args.registry:
    output.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(dir=root) as directory:
        for key in sorted(inventory):
            data = (args.registry/'objects'/key).read_bytes()
            verify(key,data)
            (Path(directory)/key).write_bytes(data)
        for key in sorted(inventory):
            (Path(directory)/key).replace(output/key)
if sorted(p.name for p in output.iterdir())!=sorted(inventory):
    parser.error('module objects differ from modules.json')
for key in inventory:
    verify(key,(output/key).read_bytes())
print('Verified',len(rows),'libraries and',len(inventory),'pinned source and license objects')
