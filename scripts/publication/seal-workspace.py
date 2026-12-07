# SPDX-FileCopyrightText: 2026 Muhammad H. Ali
# SPDX-License-Identifier: MIT
"""Seal a finished set of source repositories, package indexes and named assets."""
from pathlib import Path
import hashlib
import json
import os
import re
import subprocess
import sys

TOOL_DIR = Path(__file__).resolve().parent
ROOT = TOOL_DIR.parents[2]
REG='clythp-public-registry'
OWNER='mali5820k'
INDEX='https://raw.githubusercontent.com/mali5820k/clythp-public-registry/main/clyth-repo-store.json'
def read(path):return json.loads(path.read_bytes())
def write(path, data):path.write_text(json.dumps(data,indent=2,sort_keys=True,ensure_ascii=False)+'\n')
def hashed(path,dual=False):
    sha=hashlib.sha256()
    extra=hashlib.blake2b(digest_size=32) if dual else None
    with path.open('rb') as f:
        for chunk in iter(lambda:f.read(2**20),b''):
            sha.update(chunk)
            if extra:extra.update(chunk)
    result={'file':path.name,'bytes':path.stat().st_size,'sha256':sha.hexdigest()}
    if extra:result['blake2b256']=extra.hexdigest()
    return result

def release_notes(repo,tag,package,supplements,revision):
    if repo=='Cobralyth':
        return f"""# Clyth V1.0.0 · SDK packaging revision {revision}

The x86-64 Linux portable, Debian and RPM distributions ship the same production compiler, standard library, package-aware driver, debugger, package manager and editor support. The sealed compiler source distribution and the desktop corresponding-source supplement accompany the binaries. Editor bundles may also be installed separately.

Use the SDK tarball for a user-local installation. Extract it, add its bin directory to PATH and run `clythc --metadata`. Developer tools carry their private runtime dependencies. The new offline package mirror is clyth-source-packages-1.0.0-{revision}.tar.gz. publication-release.json identifies the final registry and offline archive. The production SDK retains native-object linking, musl, mimalloc and its qualified OpenSSL paths.

Verify the assets you download against SHA256SUMS. SDK-SHA256SUMS is the revision {revision} manifest for the six frozen SDK files. See compiler/distribution/INSTALL.md for installation and the repository's tests/release/publication/ for the release evidence.
"""
    if repo=='clyth-docs':
        return """# Clyth V1.0.0 technical documentation

The source and PDF under specifications/current/ describe the V1.0.0 language. The website archive contains the static site, its checked examples, source and original notices. Serve the extracted directory with a local HTTP server to browse it. Documentation prose uses CC BY 4.0. Source examples and tooling retain their applicable notices.
"""
    desc = ['# '+repo+' '+tag,'']
    if package:
        desc += [package['scope'],'',f"Package identity: `{package['name']}@{package['version']}`. Compiler requirement: Clyth `{package['compiler']}`. Release status: **{package['status']}**.",'',
                 'The named ZIP contains the package sources. The adjacent `.licenses.json` is the clythp notice object. Both are pinned in the registry. Preserve it when distributing sources or generated applications. See README.md for the checked example and the manual build.','']
    for row in supplements:
        desc += [row['scope'],'',f"Manual companion: `{row['archive'].rsplit('/',1)[-1]}` for `{row['target']}`. Status: **{row['status']}**. See the archive's own manifest and notices.",'']
    return '\n'.join(desc)+'\n'

def main():
    index=read(ROOT/REG/'clyth-repo-store.json')
    sdk_assets = ROOT/'Cobralyth/artifacts/v1.0.0'
    subprocess.run(['sha256sum','--strict','--quiet','-c','SDK-SHA256SUMS'],cwd=sdk_assets,check=True)
    subprocess.run([sys.executable,'-B',ROOT/'Cobralyth/tests/release/publication/check-frozen-inputs.py'],check=True)
    sdk_manifest = sdk_assets/'manifest.json' 
    revision = read(sdk_manifest)['packagingRevision']
    mirror_asset = sdk_assets/f'clyth-source-packages-1.0.0-{revision}.tar.gz'
    write(sdk_assets/'publication-release.json', {
        'schemaVersion': 1, 'languageVersion': '1.0.0', 'packagingRevision': revision,
        'qualifiedSdkManifest': hashed(sdk_manifest,True),
        'productionCompiler': (ROOT/'Cobralyth/compiler/production-release.txt').read_text().strip(),
        'registry': {'index': INDEX, 'sha256': hashed(ROOT/REG/'clyth-repo-store.json')['sha256']},
        'offlineEcosystem': hashed(mirror_asset,True),
        'registryInstallablePackages':len({p['name'] for p in index['packages']}), 'registryInstallableReleases':len(index['packages']), 'manualNativeCompanions':len(index['supplementalArtifacts'])
    })
    pkgs={p['repositoryName']:p for p in index['packages']}
    supplements=index['supplementalArtifacts']
    byname={p['name']:p for p in pkgs.values()}
    def deps(row):
        names=set()
        for d in row['dependencies']:
            dep=byname[d.split('@')[0]]
            names.update(deps(dep));names.add(dep['repositoryName'])
        return names
    order=sorted(pkgs,key=lambda n:(len(deps(pkgs[n])),n))
    order=['Cobralyth','clyth-docs']+order+['clyth-native-service-tools','clyth-native-tls-preview',REG]
    if len(order)!=26 or set(order)!={d.name for d in ROOT.iterdir() if d.is_dir()}:
        raise ValueError('expected the 26 distinct named repositories')
    repos=[]
    for n,name in enumerate(order,1):
        repo=ROOT/name
        for legal in ['README.md','LICENSE','UPSTREAM_PROVENANCE.md','ExternalLicenses.json','ExternalLicenses.md']:
            if not (repo/legal).is_file():raise ValueError(f'{name}/{legal} missing')
        pack=pkgs.get(name)
        if name == REG:
            role='registry'
        elif name == 'Cobralyth':
            role='compiler-sdk'
        elif name=='clyth-docs':
            role='documentation'
        elif pack:
            role='source-package'
        else:
            role='native-companion'
        row={'name':name,'github':'https://github.com/'+OWNER+'/'+name,'role':role,'publicationOrder':n,'releases':[]}
        if pack:
            row['packageId']=pack['name'];row['version']=pack['version'];row['dependencies']=pack['dependencies'];row['status']=pack['status']
        releases=sorted((repo/'artifacts').iterdir()) if (repo/'artifacts').exists() else []
        for folder in releases:
            if not folder.is_dir() or not re.fullmatch(r'v\d+\.\d+\.\d+',folder.name):raise ValueError(folder)
            tag=folder.name
            relevant=[s for s in supplements if s['repositoryName']==name and 'v'+s['version']==tag]
            notes=folder/'RELEASE_NOTES.md'
            release_package=next((p for p in index['packages'] if p['repositoryName']==name and 'v'+p['version']==tag),None)
            if not notes.exists() or name == 'Cobralyth':
                notes.write_text(release_notes(name,tag,release_package,relevant,revision))
            sums=[]
            for p in sorted(folder.iterdir()):
                if p.name=='SHA256SUMS':continue
                if not p.is_file() or p.is_symlink():raise ValueError('unexpected release member '+str(p))
                sums.append(hashed(p,True))
            checksum=folder/'SHA256SUMS'
            checksum.write_text(''.join(a['sha256']+'  '+a['file']+'\n' for a in sums))
            sums.append(hashed(checksum,True))
            tag_source='release-sources/'+tag if (repo/'release-sources'/tag).is_dir() else '.'
            row['releases'].append({'tag':tag,'tagSource':tag_source,'assets':sorted(sums,key=lambda a:a['file'])})
        paths={p.relative_to(repo).as_posix():p for p in repo.rglob('*') if p.is_symlink() or p.is_file()}
        commit={rel:p for rel,p in paths.items() if not rel.startswith('artifacts/')}
        for rel,p in commit.items():
            if set(Path(rel).parts)&{'.git','.build','.clythp','__pycache__'} or p.name.endswith('.pyc'):raise ValueError('generated input '+str(p))
            if p.is_symlink() and not p.resolve(strict=True).is_relative_to(repo.resolve()):raise ValueError('escaping link '+str(p))
            if p.is_file() and not p.is_symlink() and p.stat().st_size>=100*1024**2:raise ValueError('oversize Git source '+str(p))
        row['commitFiles']=sorted(commit)
        row['symlinks']={rel:os.readlink(p) for rel,p in commit.items() if p.is_symlink()}
        row['executableFiles']=sorted(rel for rel,p in commit.items() if not p.is_symlink() and p.stat().st_mode&0o111)
        repos.append(row)
    subprocess.run([sys.executable,'-B',ROOT/REG/'tools/verify-registry.py','--workspace',ROOT],check=True)
    manifest={'schemaVersion':1,'githubOwner':OWNER,'sdkVersion':'1.0.0','sdkPackagingRevision':revision,
              'compiler':(ROOT/'Cobralyth/compiler/production-release.txt').read_text().strip(),
              'registryIndex':INDEX,'repositories':repos,'registryInstallableReleases':len(index['packages']),
              'supplements':supplements,'branch':'main','releaseAssetsExcludedFromGit':True,
              'qualifications':'Cobralyth/tests/release/publication/'}
    write(ROOT/'PUBLICATION_MANIFEST.json',manifest)
    text=(TOOL_DIR/'PUBLICATION_GUIDE.in.md').read_text()
    section=['| Order | Repository | Package or role | Release tag |','|---:|---|---|---|']
    assets=[]
    for r in repos:
        name=r['name']; tags=', '.join(x['tag'] for x in r['releases']) or 'main (index)'
        section.append(f"| {r['publicationOrder']} | [{name}]({name}/README.md) | `{r.get('packageId',r['role'])}` | {tags} |")
        for release in r['releases']:
            tag=release['tag']
            assets.extend(['',f"**{name} · {tag}**",''])
            assets.extend(f"- [{a['file']}]({name}/artifacts/{tag}/{a['file']})" for a in release['assets'])
    (ROOT/'PUBLICATION_GUIDE.md').write_text(text.replace('<!-- REPOSITORIES -->','\n'.join(section)).replace('<!-- ASSETS -->','\n'.join(assets)))
    lines=[]
    for p in sorted(ROOT.rglob('*')):
        if p.is_file() and not p.is_symlink() and p!=ROOT/'SHA256SUMS':
            rel=p.relative_to(ROOT).as_posix()
            if '\n' in rel or '\\' in rel:raise ValueError(rel)
            lines.append(hashed(p)['sha256']+'  '+rel)
    (ROOT/'SHA256SUMS').write_text('\n'.join(lines)+'\n')
    print(len(repos),'repositories;',len(pkgs),'installable packages;',sum(len(r['releases']) for r in repos),'release tags;',len(lines),'checksummed files')


if __name__=='__main__':
    main()
