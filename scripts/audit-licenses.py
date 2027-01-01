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
import subprocess
import sys

from archived_license_inputs import ReleaseInputs

ROOT = Path(__file__).resolve().parents[1]
INVENTORY = ROOT / 'licenses/source-inventory.json'
OWNER = '2022 Muhammad H. Ali (mali5820k)'
# Do not enter separately maintained, immutable, generated, or third-party trees.
EXCLUDED = {'.local_test', 'clyth-stdlib', 'third-party-notices', 'artifacts', '.build', '.git', '.codex', '.aws', '.agents', 'dist', 'historical', 'og',
            'third-party', 'Clyth_V1_Release_Documentation', 'compiler-support',
            'module-src/runtime', 'ecosystem/upstream', 'benchmarks/results',
            'tests/sample-clyth-programs/historical'}
SUFFIXES = set('.clyth .go .c .h .hpp .cpp .rs .java .cs .js .mjs .sh .py .ll .lua .vim .in .sublime-syntax .csproj .xml .patch .toml'.split())
DRIVERS = {'bin/clyth', 'compiler/cli/clythc', 'compiler/development/cli/clythc',
           'compiler/development/architecture/memcheck/clyth-memcheck'}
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


def check_registry(doc, inputs):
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
            content=inputs.read(n['path'])
            if sha(content)!=n['sha256'] or ('text' in n and n['text'].encode()!=content):
                raise ValueError('changed notice or upstream source: '+n['path'])
        if not c['revision'] or not c['credits'] or not c['upstream']:raise ValueError(c['id'])
    known = {component['id'] for component in doc['components']}
    for integration in doc.get('ecosystemIntegration', []):
        if integration['component'] not in known:
            raise ValueError(f"unregistered ecosystem dependency: {integration['component']}")
        for consumer in integration['consumers']:
            if not consumer['role'] or not inputs.read(consumer['path']):
                raise ValueError(f"missing ecosystem provenance: {consumer['path']}")
    h2=next(c for c in doc['components'] if c['id']=='h2o')
    h2root=inputs.lock['packages']['h2wire']['path']+'/'
    bundle=json.loads(inputs.read(h2root+'sources.txt.licenses.json'))['components']
    if len(bundle)!=1 or bundle[0]!={k:h2[k] for k in ('id','upstream','revision','spdx','credits','sourceHeaderNotices','licenseFiles')}:
        raise ValueError('H2O source notice bundle differs from registry')
    package=inputs.package_files('h2wire')
    public=json.loads(package['ExternalLicenses.json'])['components']
    public_h2=next(c for c in public if c['id']=='h2o')
    if any(public_h2[key]!=value for key,value in bundle[0].items()):
        raise ValueError('published H2O attribution differs from the compiler registry')
    sources=package['sources.txt'].decode().splitlines()
    if not sources or len(sources)!=len(set(sources)) or set(sources)!={p for p in package if p.endswith('.clyth') and '/' not in p}:
        raise ValueError('H2O package source manifest differs from the pinned archive')
    for name in sources:
        if package[name]!=inputs.read(h2root+name):
            raise ValueError('qualified H2O source differs from release: '+name)
        if json.loads(inputs.read(h2root+name+'.licenses.json'))['components']!=bundle:
            raise ValueError('H2O source companion differs from module notice: '+name)



def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--write-inventory',action='store_true')
    parser.add_argument('--cache',type=Path,default=ROOT/'.build/official-sources',help='locally cached, pinned official release assets')
    parser.add_argument('--sdk-integration',type=Path,help='path to the pinned V1 integration sources archive')
    args=parser.parse_args()
    # The bundled modules have a dedicated upstream notice inventory.
    subprocess.run([sys.executable, '-B', ROOT/'clyth-stdlib/tools/notices.py', '--check'], check=True)
    inputs=ReleaseInputs(ROOT,args.cache,args.sdk_integration)
    doc=json.loads((ROOT/'ExternalLicenses.json').read_bytes())
    # v1.0.0's registry is a frozen compiler input. Check the new provider
    # alongside it without rewriting that historic release record.
    provider=json.loads((ROOT/'compiler/development/architecture/openssl/notice.json').read_bytes())
    if provider['id']!='openssl-4.1.1' or provider['spdx']!='Apache-2.0':
        raise ValueError('unexpected SDK OpenSSL provider or license')
    doc['components'].append(provider)
    check_registry(doc,inputs)
    # The released TLS preview preserves translated code, upstream originals and patch inputs
    # in their original form. Its independent release registry carries their source notices.
    preview=json.loads((ROOT/'licenses/native-tls-preview.json').read_bytes())
    if sha(inputs.read(preview['registry']))!=preview['registrySha256']:
        raise ValueError('changed TLS preview license registry')
    for name, entry in preview['files'].items():
        if sha(inputs.read(name))!=entry['sha256']:
            raise ValueError('changed sealed TLS preview source: '+name)
    sections=records(doc)
    # Both compiler generations carry the same upstream notices. Keep the
    # published registry intact and validate the active files independently.
    for path, origins in tuple(sections.items()):
        if path.startswith("compiler/selfhost/"):
            sections[path.replace("compiler/selfhost/", "compiler/frontend/", 1)] = origins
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
        # A prelude fragment can start with the newline separating modules.
        while start<len(source) and not source[start].strip():
            start+=1
        header_lines=source[start:start+len(lines)]
        if prefix=='// ' and header_lines and header_lines[0].startswith('/* '):
            # SPDX allows a conventional C block comment as well as line comments.
            header_lines=[line.removeprefix('/* ').removeprefix(' * ').removesuffix(' */') for line in header_lines]
        else:
            if any(not line.startswith(prefix) for line in header_lines):
                raise ValueError('incorrect source attribution: '+name)
            header_lines=[line.removeprefix(prefix) for line in header_lines]
        for owner in ('2026 Muhammad H. Ali', '2026 Muhammad H. Ali (mali5820k)', '2022-2026 Muhammad H. Ali'):
            if header_lines[:1]==['SPDX-FileCopyrightText: '+owner]:
                lines[0]='SPDX-FileCopyrightText: '+owner
        if header_lines!=lines:
            raise ValueError('incorrect source attribution: '+name)
        inventory.append(dict(path=name,header=str(header),license=lines[1].split(': ',1)[1],components=origins))
    result=dict(scope='Maintained compiler, runtime, libraries, tools, editors, benchmark, tests and research source; byte-pinned inputs have adjacent headers.',files=inventory)
    raw=json.dumps(result,ensure_ascii=False,indent=2)+'\n'
    if args.write_inventory: INVENTORY.write_text(raw)
    elif INVENTORY.read_text()!=raw:raise ValueError('source inventory differs from the checkout')
    print(len(inventory),'maintained sources;',sum(i['path']==i['header'] for i in inventory),'inline headers;',len(doc['components']),'external component records verified')


if __name__=='__main__':
    main()
