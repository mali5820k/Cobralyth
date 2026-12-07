#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2022 Muhammad H. Ali (mali5820k)
# SPDX-License-Identifier: MIT
"""Check the active production selection, source inventories and released bytes offline."""
import argparse
import gzip
import hashlib
import json
from pathlib import Path
import sys

ROOT=Path(__file__).resolve().parents[1]


def digest(path):
    with path.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()


def verify_table_notices(sdk):
    registry=json.loads((ROOT/'ExternalLicenses.json').read_bytes())['components']
    installed=json.loads((sdk/'ExternalLicenses.json').read_bytes())['components']
    for component,license_file in [('cc','CC-LICENSE'),('tables-boost-unordered','BOOST-LICENSE.txt')]:
        source=next(row for row in registry if row['id']==component)
        records=[row for row in installed if row['id']==component]
        if len(records)!=1:
            raise ValueError(f'expected one installed provenance record for {component}')
        for key in ('revision','credits','spdx','licenseFiles','sourceHeaderNotices','pinnedSourceUrl','implementationSections','publicConsumers'):
            if records[0].get(key)!=source.get(key):
                raise ValueError(f'{component} installation lost provenance field {key}')
        terms=(sdk/'licenses'/license_file).read_bytes()
        if not any(terms==f['text'].encode() and hashlib.sha256(terms).hexdigest()==f['sha256'] for f in source['licenseFiles']):
            raise ValueError(f'installed license differs from the {component} source notice')


def verify(development=False, candidate=None):
    evidence=ROOT/'tests/release'
    baseline=json.loads((evidence/'performance-baseline.json').read_text())
    release=(ROOT/'compiler/production-release.txt').read_text().strip()
    if candidate:
        public=(ROOT/'dist/releases'/candidate/'bin/clythc').resolve(strict=True)
        release=candidate
    else:
        public=(ROOT/'dist/clythc').resolve(strict=True)
    labels=json.loads((evidence/'v1-labels.json').read_text())['production']
    vector=json.loads((evidence/'vector-append.json').read_text())
    string=json.loads((evidence/'public-string.json').read_text())
    current=string
    if release!=string['release']:
        current=json.loads((evidence/'vector-lifecycle.json').read_text())
        if current['previous']!=string['release']:
            raise ValueError('vector lifecycle release has the wrong predecessor')
    if release!=current['release']:
        allocator=json.loads((evidence/'allocator.json').read_text())
        if allocator['previous']!=current['release']:
            raise ValueError('allocator release has the wrong predecessor')
        current=allocator
    language_file=evidence/'v1-language-qualification.json'
    language=json.loads(language_file.read_text()) if language_file.exists() else None
    algorithms_file=evidence/'v1-native-algorithms.json'
    algorithms=json.loads(algorithms_file.read_text()) if algorithms_file.exists() else None
    fundamentals_file=evidence/'v1-fundamentals.json'
    fundamentals=json.loads(fundamentals_file.read_text()) if fundamentals_file.exists() else None
    packaging_file=evidence/'v1-licensing.json'
    packaging=json.loads(packaging_file.read_text()) if packaging_file.exists() else None
    literal_file=evidence/'v1-literal-rows.json'
    literal=json.loads(literal_file.read_text()) if literal_file.exists() else None
    choice_file=evidence/'v1-constant-choices.json'
    choice=json.loads(choice_file.read_text()) if choice_file.exists() else None
    tables_file=evidence/'v1-grouped-tables.json'
    tables=json.loads(tables_file.read_bytes()) if tables_file.exists() else None
    provenance_file=evidence/'v1-table-provenance.json'
    provenance=json.loads(provenance_file.read_bytes()) if provenance_file.exists() else None
    probe_file=evidence/'v1-probe-reuse.json'
    probe=json.loads(probe_file.read_bytes()) if probe_file.exists() else None
    locality_file=evidence/'v1-clone-demand.json'
    locality=json.loads(locality_file.read_bytes()) if locality_file.exists() else None
    shipping_file=evidence/'v1-release.json'
    shipping=json.loads(shipping_file.read_bytes()) if shipping_file.exists() else None
    ecosystem_file=evidence/'v1-ecosystem.json'
    ecosystem=json.loads(ecosystem_file.read_bytes()) if ecosystem_file.exists() else None
    custom_file=evidence/'v1-custom-hash.json'
    custom=json.loads(custom_file.read_bytes()) if custom_file.exists() else None
    arrays_file=evidence/'v1-array-types.json'
    arrays=json.loads(arrays_file.read_bytes()) if arrays_file.exists() else None
    is_arrays=arrays is not None and release==arrays['release']
    is_custom=custom is not None and (release==custom['release'] or is_arrays)
    is_ecosystem=ecosystem is not None and (release==ecosystem['release'] or is_custom)
    is_shipping=shipping is not None and (release==shipping['release'] or is_ecosystem)
    is_locality=locality is not None and (release==locality['release'] or is_shipping)
    is_probe=probe is not None and (release==probe['release'] or is_locality)
    is_provenance=provenance is not None and (release==provenance['release'] or is_probe)
    is_tables=tables is not None and (release==tables['release'] or is_provenance)
    is_choice=choice is not None and (release==choice['release'] or is_tables)
    is_literal=literal is not None and (release==literal['release'] or is_choice)
    is_packaging=packaging is not None and (release==packaging['release'] or is_literal)
    is_fundamentals=fundamentals is not None and (release==fundamentals['release'] or is_packaging)
    is_algorithms=algorithms is not None and (release==algorithms['release'] or is_fundamentals)
    if language and (release==language['release'] or is_algorithms):
        if current['release']!=language['previous'] or current['allocator_sha256']!=language['allocator_sha256']:
            raise ValueError('language release changed its baseline or allocator')
        current=language
    if is_algorithms:
        if current is not language or algorithms['previous']!=current['release'] or algorithms['allocator_sha256']!=current['allocator_sha256']:
            raise ValueError('native algorithms release changed its baseline or allocator')
        current=algorithms
    if is_fundamentals:
        if current is not algorithms or fundamentals['previous']!=current['release'] or fundamentals['allocator_sha256']!=current['allocator_sha256']:
            raise ValueError('fundamentals release changed its baseline or allocator')
        current=fundamentals
    if is_packaging:
        if current is not fundamentals or packaging['previous']!=current['release']:
            raise ValueError('licensing package has the wrong predecessor')
        for key in ('frontend_sha256','llvm_sha256','allocator_sha256','prelude_sha256'):
            if packaging[key]!=current[key]:
                raise ValueError(f'licensing package changed qualified code: {key}')
        for member in ('lib/platform.o','lib/standard.o','lib/allocator.o'):
            if packaging['assets'][member]!=current['assets'][member]:
                raise ValueError(f'licensing package changed qualified native input: {member}')
        current=packaging
    if is_literal:
        if current is not packaging or literal['previous']!=current['release']:
            raise ValueError('literal-row release has the wrong predecessor')
        for member,expected in current['assets'].items():
            if member!='libexec/frontend' and literal['assets'].get(member)!=expected:
                raise ValueError(f'literal-row release changed a protected SDK member: {member}')
        if literal['prelude_sha256']!=current['prelude_sha256'] or literal['allocator_sha256']!=current['allocator_sha256']:
            raise ValueError('literal-row release changed its standard library or allocator')
        current=literal
    if is_choice:
        if current is not literal or choice['previous']!=current['release']:
            raise ValueError('constant-address release has the wrong predecessor')
        protected=set(current['assets'])-{'libexec/frontend','THIRD_PARTY_PROVENANCE.md'}
        if set(choice['assets'])!=set(current['assets']) or any(choice['assets'][m]!=current['assets'][m] for m in protected):
            raise ValueError('constant-address release changed a protected SDK asset')
        if any(choice[k]!=current[k] for k in ('allocator_sha256','prelude_sha256')):
            raise ValueError('constant-address release changed its allocator or standard library')
        current=choice
    if is_tables:
        if current is not choice or tables['previous']!=current['release']:
            raise ValueError('grouped table release has the wrong predecessor')
        changed={'ExternalLicenses.json','THIRD_PARTY_PROVENANCE.md','lib/platform.o','libexec/frontend','libexec/notices.py'}
        if (set(tables['assets'])!=set(current['assets']) or tables['allocator_sha256']!=current['allocator_sha256']
                or any(tables['assets'][k]!=v for k,v in current['assets'].items() if k not in changed)):
            raise ValueError('grouped table release changed a protected SDK asset')
        current=tables
    if is_provenance:
        if current is not tables or provenance['previous']!=current['release']:
            raise ValueError('table provenance package has the wrong predecessor')
        for field in ('source_sha256','llvm_sha256','allocator_sha256'):
            if provenance[field]!=current[field]:
                raise ValueError(f'provenance packaging changed a qualified input: {field}')
        # The native platform contains the inspectable prelude, including its source headers.
        repackaged={'ExternalLicenses.json','THIRD_PARTY_PROVENANCE.md','lib/platform.o','libexec/frontend','libexec/notices.py'}
        if (set(provenance['assets'])!=set(current['assets'])|{'licenses/BOOST-LICENSE.txt'}
                or any(provenance['assets'][k]!=v for k,v in current['assets'].items() if k not in repackaged)):
            raise ValueError('table provenance packaging changed a protected SDK member')
        verify_table_notices(public.parents[1])
        current=provenance
    if is_probe:
        if current is not provenance or probe['previous']!=current['release']:
            raise ValueError('lookup fusion release has the wrong predecessor')
        if any(probe[k]!=current[k] for k in ('flags','native_target','allocator_sha256')):
            raise ValueError('lookup fusion release changed its allocator or native configuration')
        changed={'libexec/frontend','lib/platform.o','THIRD_PARTY_PROVENANCE.md'}
        if (set(probe['assets'])!=set(current['assets']) or
                any(probe['assets'][k]!=v for k,v in current['assets'].items() if k not in changed)):
            raise ValueError('lookup fusion release changed a protected distribution asset')
        current=probe
    if is_locality:
        if current is not probe or locality['previous']!=current['release']:
            raise ValueError('clone locality release has the wrong predecessor')
        changed={'libexec/frontend','lib/platform.o','THIRD_PARTY_PROVENANCE.md','ExternalLicenses.json'}
        if (any(locality[k]!=current[k] for k in ('flags','native_target','allocator_sha256'))
                or set(locality['assets'])!=set(current['assets'])
                or any(locality['assets'][k]!=v for k,v in current['assets'].items() if k not in changed)):
            raise ValueError('clone locality release changed protected assets or native configuration')
        current=locality
    if is_shipping:
        if current is not locality or shipping['previous']!=current['release']:
            raise ValueError('incorrect release-preparation predecessor')
        changed={'bin/clythc','libexec/frontend','libexec/diagnostics.py','libexec/resolve-zig.sh',
                 'libexec/zig-c.sh','libexec/zig-c++.sh'}
        if (set(shipping['assets'])!=set(current['assets'])
                or any(shipping['assets'][k]!=v for k,v in current['assets'].items() if k not in changed)
                or any(shipping[k]!=current[k] for k in ('allocator_sha256','prelude_sha256','flags','native_target'))):
            raise ValueError('release preparation changed protected qualified inputs')
        for member,source in [('bin/clythc','compiler/cli/clythc'),('libexec/diagnostics.py','compiler/build/diagnostics.py'),
                              ('libexec/resolve-zig.sh','scripts/resolve-zig.sh'),('libexec/zig-c.sh','scripts/zig-c.sh'),
                              ('libexec/zig-c++.sh','scripts/zig-c++.sh')]:
            if digest(ROOT/source)!=shipping['assets'][member]:
                raise ValueError(f'release source differs from installed {member}')
        current=shipping
    if is_ecosystem:
        if current is not shipping or ecosystem['previous']!=shipping['release']:
            raise ValueError('incorrect ecosystem SDK predecessor')
        allowed={'lib/platform.o','lib/standard.o','libexec/frontend'}
        if (set(ecosystem['assets'])!=set(shipping['assets'])
                or any(ecosystem['assets'][k]!=v for k,v in shipping['assets'].items() if k not in allowed)
                or any(ecosystem[k]!=shipping[k] for k in ('allocator_sha256','flags','native_target'))):
            raise ValueError('ecosystem qualification changed protected assets or target')
        control=json.loads((evidence/'v1-ecosystem-evidence/erase-check-qualification.json').read_bytes())
        if (control['candidate']!=ecosystem['release'] or control['baseline']!=shipping['release']
                or set(control['unchangedExecutables'])!={'value-view','vector-methods','json-model','native-sort-exception','record-map'}):
            raise ValueError('ordinary application code identity evidence differs')
        current=ecosystem
    if is_custom:
        if current is not ecosystem or custom['previous']!=current['release']:
            raise ValueError('incorrect custom hash placement predecessor')
        allowed={'lib/platform.o','libexec/frontend'}
        if (set(custom['assets'])!=set(current['assets'])
                or any(custom['assets'][k]!=v for k,v in current['assets'].items() if k not in allowed)
                or any(custom[k]!=current[k] for k in ('source_sha256','allocator_sha256','flags','native_target'))):
            raise ValueError('custom hash qualification changed protected compiler or SDK inputs')
        current=custom
    if is_arrays:
        if arrays['previous']!=current['release'] or set(arrays['assets'])!=set(current['assets']):
            raise ValueError('incorrect array syntax SDK lineage')
        if any(arrays['assets'][k]!=v for k,v in current['assets'].items() if k!='libexec/frontend'):
            raise ValueError('array syntax changed a protected SDK asset')
        current=arrays
    if (public != ROOT/'dist/releases'/release/'bin/clythc' or release!=current['release']
            or string['previous']!=vector['release'] or vector['previous']!=labels['release']
            or labels['previous']!=baseline['release']):
        raise ValueError('public selection or release lineage differs from the qualification receipt')
    for member,expected in current['assets'].items():
        if digest(public.parents[1]/member)!=expected:raise ValueError(f'changed distribution member: {member}')
    raw=gzip.decompress((evidence/current['bootstrap_receipt']).read_bytes())
    if hashlib.sha256(raw).hexdigest()!=current['bootstrap_sha256']:
        raise ValueError('archived bootstrap receipt digest mismatch')
    # A fresh checkout has its own paths and timings. Its stage products must still match.
    for records in (json.loads(raw),json.loads((public.parents[1]/'bootstrap-receipt.json').read_text())):
        stages={r['stage']:r for r in records if 'stage' in r}
        for tag in ('stage2','stage3'):
            stage=stages[tag]
            if (stage['binary'],stage['ir'],stage['source_sha256']) != (current['frontend_sha256'],current['llvm_sha256'],current['source_sha256']):
                raise ValueError(f'{tag} differs from the qualified native build')
    if 'allocator_sha256' in current:
        provider=next(r for r in records if r.get('allocator')=='mimalloc-v3.7.1')
        upstream=ROOT/'third-party/mimalloc'
        files={str(p.relative_to(upstream)):digest(p) for p in upstream.rglob('*') if p.is_file()}
        if (provider['object_sha256']!=current['allocator_sha256'] or
                provider['wrapper_sha256']!=digest(ROOT/'runtime/allocator.c') or
                provider['upstream_sources']!=files):
            raise ValueError('allocator inputs differ from the qualified bootstrap')
        for stage in ('stage2','stage3'):
            if 'allocator.o' not in [Path(p).name for p in stages[stage]['link_inputs']]:
                raise ValueError(f'{stage} missing the production allocator')
    compiler=ROOT/'compiler/selfhost';stdlib=ROOT/'stdlib'
    canonical=b''.join((compiler/name).read_bytes()+b'\n' for name in (compiler/'sources.txt').read_text().splitlines())
    prelude=b'\n'.join((stdlib/name).read_bytes() for name in (stdlib/'sources.txt').read_text().splitlines())
    if hashlib.sha256(canonical).hexdigest()!=stages['stage3']['source_sha256'] or hashlib.sha256(prelude).hexdigest()!=current['prelude_sha256']:
        raise ValueError('working production sources differ from the qualified inputs')
    if current is language or is_algorithms:
        verify_sealed(evidence,release,current['source_only'],current)
        if digest(evidence/current['validation_receipt'])!=current['validation_sha256']:
            raise ValueError('archived release validation digest mismatch')
        if is_tables:
            validation=json.loads(gzip.decompress((evidence/current['validation_receipt']).read_bytes()))
            if validation['selected']!=release or validation['previous']!=current['previous']:
                raise ValueError('table selection evidence belongs to a different release')
            for name, expected in validation['measurements'].items():
                if digest(ROOT/name)!=expected:
                    raise ValueError(f'table qualification evidence changed: {name}')
    print('staged' if candidate else 'production',public,current['frontend_sha256'])
    if development:
        data=json.loads((evidence/'development-generations.json').read_text())
        tag=(ROOT/'compiler/development/release.txt').read_text().strip()
        frontend=ROOT/'dist/releases'/tag/'libexec/frontend'
        if (current is language or is_algorithms) and tag==language['development_release']:
            verify_sealed(evidence,tag,language['development_source_only'],language)
            print('development',frontend.parents[1]/'bin/clythc',digest(frontend))
            return
        nested=json.loads((evidence/'nested-routines.json').read_text())
        contracts=json.loads((evidence/'routine-contracts.json').read_text())
        if contracts['previous']!=nested['release']:
            raise ValueError('routine contract release has the wrong predecessor')
        if tag in (contracts['release'],nested['release']):
            expected=contracts if tag==contracts['release'] else nested
            records=json.loads((frontend.parents[1]/'bootstrap-receipt.json').read_bytes())
            data={r['stage']:r for r in records if 'stage' in r}
            if data['stage2']['ir']!=data['stage3']['ir'] or data['stage3']['ir']!=expected['llvm'] or digest(frontend)!=expected['frontend']:
                raise ValueError('nested routine compiler differs from its qualification')
        elif tag!=nested['previous']:
            raise ValueError('unrecognized development release')
        if digest(frontend)!=data['stage2']['binary'] or digest(frontend)!=data['stage3']['binary']:
            raise ValueError('development release differs from its converged frontend')
        print('development',frontend.parents[1]/'bin/clythc',digest(frontend))


def verify_sealed(evidence,release,receipt,qualification):
    sys.path.insert(0,str(ROOT/'compiler/build'))
    from distribution import tree_digest
    sdk=ROOT/'dist/releases'/release
    sealed=json.loads((evidence/receipt).read_text())
    target=(sdk/'zig/x86_64-linux/zig-x86_64-linux-0.16.0').resolve(strict=True)
    if (target.parent!=ROOT/'dist/toolchains' or target.name!=tree_digest(target)
            or not sealed['enclosing_filesystem_sandbox'] or not sealed['matches_current_package']
            or sealed['release']!=release or sealed['stage2']!=sealed['stage3']
            or sealed['stage3']!=digest(sdk/'libexec/frontend')
            or sealed['stage3']!=qualification['frontend_sha256']
            or sealed['stage3_llvm']!=qualification['llvm_sha256']):
        raise ValueError(f'sealed package or toolchain differs from qualification: {release}')
    payload=tree_digest(sdk,skip=('zig','bootstrap-receipt.json'))
    if release!='clyth-v1.0.0-'+hashlib.sha256((target.name+payload).encode()).hexdigest():
        raise ValueError(f'package content digest differs: {release}')


if __name__=='__main__':
    ap=argparse.ArgumentParser(description=__doc__);ap.add_argument('--development',action='store_true')
    ap.add_argument('--candidate',help='qualify a staged SDK prior to changing public selection')
    args=ap.parse_args()
    verify(args.development,args.candidate)
