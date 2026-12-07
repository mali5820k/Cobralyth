#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2022 Muhammad H. Ali (mali5820k)
# SPDX-License-Identifier: MIT
"""Verify maintained source headers, content-pinned upstream records and source notice bundles."""
import argparse
from collections import Counter, defaultdict
import hashlib
import json
import os
from pathlib import Path
import tomllib

ROOT = Path(__file__).resolve().parents[1]
INVENTORY = ROOT / 'licenses/source-inventory.json'
OWNER = '2022 Muhammad H. Ali (mali5820k)'
# Do not enter separately maintained, immutable, generated, or third-party trees.
EXCLUDED = {'third-party-notices', 'artifacts', '.build', '.git', '.codex', '.aws', '.agents', 'dist', 'historical', 'og',
            'third-party', 'Clyth_V1_Release_Documentation', 'compiler-support',
            'module-src/runtime', 'ecosystem/upstream', 'benchmarks/results',
            'tests/sample-clyth-programs/historical'}
SUFFIXES = set('.clyth .go .c .h .hpp .cpp .rs .java .cs .js .mjs .sh .py .ll .lua .vim .in .sublime-syntax .csproj .xml .patch .toml'.split())
DRIVERS = {'bin/clyth', 'compiler/cli/clythc', 'compiler/development/cli/clythc'}
# Byte-stable compiler inputs, recovered workloads and positional diagnostic fixtures.
FROZEN_INPUTS = ('compiler/bootstrap-lib/', 'stdlib/', 'tests/conformance/',
                 'packages/native/h2o/', 'packages/native/server/')
def source_paths():
    for folder, dirs, files in os.walk(ROOT):
        base = Path(folder).relative_to(ROOT)
        dirs[:] = sorted(name for name in dirs if str(base/name) not in EXCLUDED
                         and name not in ('__pycache__','licenses','node_modules')
                         and not (ROOT/base/name).is_symlink())
        for name in sorted(files):
            path = base/name
            if (ROOT/path).is_symlink(): continue
            if path.suffix in SUFFIXES or str(path) in DRIVERS or (
                    path.suffix == '.json' and base.parts[:1] == ('lsp',)):
                yield path


def records(registry):
    result = defaultdict(list)
    for c in registry['components']:
        for s in c['derivedComponents']:
            result[s['path']].append((c,s))
    return result


def attribution(name, sections):
    lines = ['SPDX-FileCopyrightText: ' + OWNER]
    terms = ['MIT']
    origins = []
    for c, s in sections.get(name, []):
        cid=c['id']
        if s['fileContribution']=='adapted-code':
            license = c['spdx']
            if cid == 'sort-glidesort': license = 'Apache-2.0'
            if ' OR ' in license: license = '('+license+')'
            if license not in terms: terms.append(license)
            for credit in s.get('holders',c['credits']):
                line='SPDX-FileCopyrightText: '+credit
                if line not in lines: lines.append(line)
        origins.append(cid)
        lines.append('Provenance ('+cid+'): '+s['scope'])
    lines.insert(1,'SPDX-License-Identifier: '+' AND '.join(terms))
    if origins: lines.append('See ExternalLicenses.json for revisions, original notices and license texts.')
    return lines, origins


def companion(p):
    name=str(p)
    if name == 'REUSE.toml': return False
    return (p.suffix in {'.patch','.json','.xml','.csproj','.sublime-syntax','.toml'} or
            (name.startswith(FROZEN_INPUTS) and p.suffix in {'.clyth','.in','.ll'}) or
            (p.parts[0]=='benchmarks' and p.parts[1]!='harness') or
            name in {'runtime/allocator.c', 'experimental/byte-kernels/window-input.ll'})


def comment(p):
    if str(p) == 'REUSE.toml': return '# '
    if p.suffix=='.vim': return '" '
    if p.suffix=='.lua': return '-- '
    if p.suffix=='.ll': return '; '
    if p.suffix in {'.sh','.py'} or str(p) in DRIVERS:return '# '
    return '// '


def sha(b):return hashlib.sha256(b).hexdigest()


def check_registry(doc):
    if (ROOT/'LICENSE').read_bytes() != (ROOT/'licenses/compiler-license.md').read_bytes():
        raise ValueError('compiler and root MIT notices differ')
    for annotation in tomllib.loads((ROOT/'REUSE.toml').read_text())['annotations']:
        for pattern in annotation['path']:
            if not any(p.is_file() for p in ROOT.glob(pattern)):
                raise ValueError('source annotation matches no files: '+pattern)
    for dependency in doc['sdkBuildDependencies']:
        notice=(ROOT/dependency['licenseFile']).read_bytes()
        if sha(notice)!=dependency['sha256'] or notice!=dependency['licenseText'].encode():
            raise ValueError('altered SDK notice: '+dependency['name'])
    for c in [doc['projectLicense'],*doc['components']]:
        for n in c.get('vendoredFiles',[])+c['licenseFiles']+c.get('additionalNotices',[]):
            content=(ROOT/n['path']).read_bytes()
            if sha(content)!=n['sha256'] or ('text' in n and n['text'].encode()!=content):
                raise ValueError('changed notice or upstream source: '+n['path'])
        if not c['revision'] or not c['credits'] or not c['upstream']:raise ValueError(c['id'])
    known = {component['id'] for component in doc['components']}
    for integration in doc.get('ecosystemIntegration', []):
        if integration['component'] not in known:
            raise ValueError(f"unregistered ecosystem dependency: {integration['component']}")
        for consumer in integration['consumers']:
            if not consumer['role'] or not (ROOT / consumer['path']).is_file():
                raise ValueError(f"missing ecosystem provenance: {consumer['path']}")
    h2=next(c for c in doc['components'] if c['id']=='h2o')
    bundle=json.loads((ROOT/'packages/native/h2o/sources.txt.licenses.json').read_text())['components']
    if len(bundle)!=1 or bundle[0]!={k:h2[k] for k in ('id','upstream','revision','spdx','credits','sourceHeaderNotices','licenseFiles')}:
        raise ValueError('H2O source notice bundle differs from registry')
    for source in (ROOT/'packages/native/h2o').glob('*.clyth'):
        companion=source.with_suffix('.clyth.licenses.json')
        if json.loads(companion.read_bytes())['components'] != bundle:
            raise ValueError('H2O source companion differs from module notice: '+source.name)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--write-inventory',action='store_true')
    args=parser.parse_args()
    doc=json.loads((ROOT/'ExternalLicenses.json').read_bytes())
    check_registry(doc)
    # The released TLS preview preserves translated code, upstream originals and patch inputs
    # in their original form. Its independent release registry carries their source notices.
    preview=json.loads((ROOT/'licenses/native-tls-preview.json').read_bytes())
    if sha((ROOT/preview['registry']).read_bytes())!=preview['registrySha256']:
        raise ValueError('changed TLS preview license registry')
    sections=records(doc)
    inventory=[]
    for p in sorted(source_paths()):
        name=str(p)
        if name in preview['files']:
            entry=preview['files'][name]
            if sha((ROOT/p).read_bytes())!=entry['sha256']:
                raise ValueError('changed sealed TLS preview source: '+name)
            inventory.append(dict(path=name,header=preview['registry'],license=entry['license'],components=entry['components']))
            continue
        lines,origins=attribution(name,sections)
        adjacent=Path(name+'.license')
        # Older frozen sources use sidecars. Newly authored sources may
        # already carry the complete notice in their qualified bytes.
        header=adjacent if companion(p) and (ROOT/adjacent).is_file() else p
        prefix='' if header==adjacent else comment(p)
        source=(ROOT/header).read_text().splitlines()
        start=1 if source and source[0].startswith('#!') else 0
        for owner in ('2026 Muhammad H. Ali', '2026 Muhammad H. Ali (mali5820k)', '2022-2026 Muhammad H. Ali'):
            if source[start:start+1]==[prefix+'SPDX-FileCopyrightText: '+owner]:
                lines[0]='SPDX-FileCopyrightText: '+owner
        if source[start:start+len(lines)]!=[prefix+l for l in lines]:
            raise ValueError('incorrect source attribution: '+name)
        inventory.append(dict(path=name,header=str(header),license=lines[1].split(': ',1)[1],components=origins))
    result=dict(scope='Maintained compiler, runtime, libraries, tools, editors, benchmark, tests and research source; byte-pinned inputs have adjacent headers.',files=inventory)
    raw=json.dumps(result,ensure_ascii=False,indent=2)+'\n'
    if args.write_inventory: INVENTORY.write_text(raw)
    elif INVENTORY.read_text()!=raw:raise ValueError('source inventory differs from the checkout')
    print(len(inventory),'maintained sources;',sum(i['path']==i['header'] for i in inventory),'inline headers;',len(doc['components']),'external component records verified')


if __name__=='__main__':
    main()
