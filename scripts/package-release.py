#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2022 Muhammad H. Ali (mali5820k)
# SPDX-License-Identifier: MIT
"""Publish qualified Clyth SDK formats from a common FHS payload."""
import argparse
import gzip
import hashlib
import json
import os
from pathlib import Path
import platform
import shutil
import subprocess
import tarfile
import tempfile

ROOT = Path(__file__).resolve().parents[1]
CONFIG = ROOT/'compiler/distribution'
# Qualification date in UTC, shared by every archive and package manager.
ARCHIVE_EPOCH = 1795910400
WORK = ROOT/'.build/package-release'
SOURCE_DIRS = ('compiler', 'compiler-support', 'stdlib', 'runtime', 'lsp', 'scripts',
               'tests', 'packages/native/tests', 'licenses', 'third-party', 'third-party-licenses', 'benchmarks', 'ecosystem/tests',
               'ecosystem/controls', 'ecosystem/upstream', 'ecosystem/cdb', 'ecosystem/clythp',
               'module-src', 'optional')
SOURCE_FILES = ('VERSION', 'LICENSE', 'README.md', 'ExternalLicenses.json', 'THIRD_PARTY_PROVENANCE.md',
                'REUSE.toml', 'ecosystem/README.md', 'ecosystem/PROVENANCE.md', 'assets', 'examples/array-types', 'examples/project-config', 'examples/cdb-workshop', 'experimental/native-tls', 'third-party.lock', 'build_bootstrapped_binary.sh', 'install.sh',
                'uninstall.sh', 'benchmark.sh', 'packages/README.md', 'packages/official-sources.lock.json', 'packages/native/README.md')
PACKAGES = ('filesystem', 'h2o', 'json', 'server', 'threading')
SOURCE_PACKAGES = ('raycore', 'graphics', 'digest', 'gui', 'http', 'serial', 'sha256', 'tlsclient', 'tlsio', 'tlskeys', 'tlsrecords', 'tlsserver', 'x25519', 'x509')


def sha(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def read_json(path):
    return json.loads(path.read_bytes())


def run(args, **kw):
    return subprocess.run(args, check=True, **kw)


def write_json(path, data):
    path.write_text(json.dumps(data, sort_keys=True, indent=2)+'\n')


def copy(src, dst):
    dst.parent.mkdir(parents=True, exist_ok=True)
    if src.is_dir():
        shutil.copytree(src, dst, symlinks=False, ignore=shutil.ignore_patterns('.build','__pycache__'))
    else:
        shutil.copy2(src, dst)


def tar_gz(destination, base, transform, entries, *, excludes=()):
    cmd = ['tar', '--sort=name', f'--mtime=@{ARCHIVE_EPOCH}', '--owner=0', '--group=0', '--numeric-owner',
           '--mode=u+rwX,go+rX,go-w', '--format=gnu', '--transform='+transform,
           *('--exclude='+name for name in excludes), '-C', str(base), '-cf', '-', '--', *entries]
    with destination.open('wb') as output, subprocess.Popen(cmd, stdout=subprocess.PIPE) as archive:
        run(['gzip', '-n', '-4'], stdin=archive.stdout, stdout=output)
        if archive.wait():
            raise RuntimeError('source or payload changed while archiving')


def source_entries():
    entries = [*SOURCE_FILES, *SOURCE_DIRS,
               *('packages/native/' + name for name in PACKAGES),
               *('packages/incubator/' + name for name in SOURCE_PACKAGES)]
    registry = read_json(ROOT / 'ExternalLicenses.json')
    references = [(row['licenseFile'], row['sha256']) for row in registry['sdkBuildDependencies']]
    for component in [registry['projectLicense'], *registry['components']]:
        for field in ('licenseFiles', 'additionalNotices', 'vendoredFiles'):
            references.extend((row['path'], row['sha256']) for row in component.get(field, []))
    roots = set(map(Path, entries))
    additional = set()
    for name, expected in references:
        path = Path(name)
        if path.is_absolute() or '..' in path.parts or sha(ROOT / path) != expected:
            raise ValueError(f'invalid source distribution provenance input: {name}')
        if path not in roots and roots.isdisjoint(path.parents):
            additional.add(name)
    return entries + sorted(additional)


def archive_source(destination, work, base):
    """Give the source distribution an independently verifiable notice inventory."""
    staged = work/'release-source'
    staged.mkdir()
    def exclude(folder, names):
        omitted = {n for n in names if n in {'.build', '.git', '__pycache__'} or n.endswith('.pyc')}
        if Path(folder) == ROOT/'compiler':
            omitted.update({'history', 'development'})
        if Path(folder) == ROOT/'benchmarks/results':
            omitted.update(set(names) - {'schema-v1.json'})
        return omitted
    for name in source_entries():
        src, dst = ROOT/name, staged/name
        dst.parent.mkdir(parents=True, exist_ok=True)
        if src.is_dir():
            shutil.copytree(src, dst, symlinks=True, copy_function=os.link, ignore=exclude)
        else:
            os.link(src, dst, follow_symlinks=False)

    # Work only on the staged inventory. All other files retain their exact
    # maintained bytes, including module-level and upstream notices.
    inventory = staged/'licenses/source-inventory.json'
    inventory.unlink()
    run(['python3','-B',staged/'scripts/audit-licenses.py','--write-inventory'])
    master = read_json(ROOT/'licenses/source-inventory.json')['files']
    expected = [row for row in master if (staged/row['path']).is_file()]
    actual = read_json(inventory)['files']
    if actual != expected:
        before = {row['path']: row for row in expected}
        after = {row['path']: row for row in actual}
        changed = sorted(path for path in before.keys() | after.keys() if before.get(path) != after.get(path))
        raise ValueError(f'source distribution attribution differs from its maintained records: {changed}')
    tar_gz(destination,staged,f'flags=rh;s|^|{base}/|',sorted(p.name for p in staged.iterdir()))


def tree_hash(folder):
    entries = []
    for item in sorted(folder.rglob('*')):
        if item.is_symlink():
            raise ValueError(f'unexpected link in qualified tool assets: {item}')
        if item.is_file():
            entries.append([item.relative_to(folder).as_posix(), sha(item)])
    return hashlib.sha256(json.dumps(entries, separators=(',', ':')).encode()).hexdigest()


def stage_developer_tools(prefix, pin, work, prepared, qualification):
    compiler = ROOT/'dist/releases'/pin/'bin/clythc'
    for project in ('cdb', 'clythp'):
        build = (prepared or work)/project
        if not prepared:
            run([ROOT/'ecosystem'/project/'build.sh', build], env=os.environ|{'CLYTHC':str(compiler)})
        for name, expected in qualification[project].items():
            src = build/name
            if not src.is_file() or sha(src) != expected:
                raise ValueError(f'unqualified {project} artifact: {name}')
            if project == 'clythp':
                dest = prefix/'lib/clyth/clythp'/name
            elif name in ('cdb','cdb-gui','cdb-session-host'):
                dest = prefix/'bin'/name
            elif name.startswith('cdb.cmod'):
                dest = prefix/'share/clyth/modules'/name
            else:
                dest = prefix/'share/licenses/clyth/tools'/name
            copy(src, dest)
        copy(ROOT/'ecosystem'/project/'README.md', prefix/'share/doc/clyth'/project/'README.md')
    (prefix/'bin/clythp').symlink_to('../lib/clyth/clythp/bin/clythp')


def stage_desktop(prefix, inputs, qualification):
    # A closed, byte-pinned tree. The loader is private to this executable.
    if not inputs.is_dir() or tree_hash(inputs) != qualification['treeSha256']:
        raise ValueError('supply the qualified desktop tree with --desktop. See compiler/distribution/INSTALL.md')
    copy(inputs, prefix/'lib/clyth/cdb-desktop')
    copy(CONFIG/'cdb-desktop', prefix/'bin/cdb-desktop')
    if sha(prefix/'bin/cdb-desktop') != qualification['launcherSha256']:
        raise ValueError('desktop launcher differs from qualification')


def stage(payload, pin, release, prepared, qualification, desktop):
    prefix = payload/'usr'
    # The launcher reports the real SDK directory's basename as its release ID.
    # Keep the immutable release name through relocation and retain the FHS alias.
    private = prefix/'lib/clyth'
    sdk = private/'releases'/pin
    copy(ROOT/'dist/releases'/pin, sdk)
    # Revision 1 installed a real directory at sdk/. Both dpkg and RPM can
    # replace its launcher file atomically during upgrade.
    previous_entry=private/'sdk/bin/clythc'
    previous_entry.parent.mkdir(parents=True)
    previous_entry.symlink_to(Path('../../releases')/pin/'bin/clythc')
    # Fresh bootstrap receipts contain host paths and build timings. Ship the
    # immutable qualified receipt after the verifier checks generation identities.
    raw = gzip.decompress((ROOT/'tests/release'/release['bootstrap_receipt']).read_bytes())
    if hashlib.sha256(raw).hexdigest()!=release['bootstrap_sha256']:
        raise ValueError('qualification receipt differs')
    (sdk/'bootstrap-receipt.json').write_bytes(raw)
    for member, expected in release['assets'].items():
        if sha(sdk/member)!=expected:
            raise ValueError(f'changed SDK member {member}')
    command = prefix/'bin'
    command.mkdir()
    for name, asset in qualification['packageDriver'].items():
        src = CONFIG/name
        if sha(src) != asset['sha256']:
            raise ValueError(f'unqualified installed package driver: {name}')
        copy(src, prefix/asset['path'])
    # Existing package build recipes locate the SDK relative to the real
    # compiler path. Expose its qualified files through relocatable links.
    driver_sdk = private/'driver'/pin
    for item in sorted(sdk.iterdir()):
        if item.name != 'bin':
            (driver_sdk/item.name).symlink_to(Path('../../releases')/pin/item.name)
    (command/'clythc').symlink_to(Path('../lib/clyth/driver')/pin/'bin/clythc')
    share = prefix/'share/clyth'
    qualified_editors=ROOT/'tests/release'/qualification['editorChecksums']
    for row in qualified_editors.read_text().splitlines():
        expected, relative = row.split()
        bundle=ROOT/relative
        if bundle.parent!=ROOT/'dist/lsp' or sha(bundle)!=expected:
            raise ValueError(f'unqualified editor bundle: {relative}')
        copy(bundle,share/'editors'/bundle.name)
    for name, spec in qualification['tools'].items():
        dest=command/name
        if 'editorBundle' in spec:
            with tarfile.open(share/'editors'/spec['editorBundle']) as archive:
                info=archive.getmember(spec['member'])
                if not info.isfile():
                    raise ValueError(f'{name} must identify an executable file')
                with archive.extractfile(info) as source, dest.open('xb') as target:
                    shutil.copyfileobj(source,target)
        else:
            copy(ROOT/spec['qualifiedFile'],dest)
        if sha(dest)!=spec['sha256']:
            raise ValueError(f'unqualified executable: {name}')
        dest.chmod(0o755)
    copy(ROOT/'stdlib', share/'stdlib')
    copy(ROOT/'examples/array-types', share/'examples/array-types')
    copy(ROOT/'examples/cdb-workshop', share/'examples/cdb-workshop')
    for name in ('LICENSE','ExternalLicenses.json','THIRD_PARTY_PROVENANCE.md'):
        copy(sdk/name,prefix/'share/licenses/clyth'/name)
    copy(CONFIG/'notices',prefix/'share/licenses/clyth/tools')
    stage_developer_tools(prefix,pin,payload.parent,prepared,qualification['ecosystem'])
    stage_desktop(prefix,desktop,qualification['desktop'])
    copy(ROOT/'ExternalLicenses.json', prefix/'share/licenses/clyth/distribution/ExternalLicenses.json')
    copy(ROOT/'THIRD_PARTY_PROVENANCE.md', prefix/'share/licenses/clyth/distribution/THIRD_PARTY_PROVENANCE.md')
    doc=prefix/'share/doc/clyth'
    copy(CONFIG/'INSTALL.md',doc/'README.md')
    copy(CONFIG/'LINKING.md',doc/'LINKING.md')
    copy(ROOT/'ecosystem/cdb/gui/README.md',doc/'cdb'/'desktop.md')
    copy(ROOT/'compiler/DIAGNOSTICS.md',doc/'DIAGNOSTICS.md')
    copy(ROOT/'LICENSE',doc/'copyright')
    with (doc/'copyright').open('a') as f:
        f.write('\nThird-party notices and terms follow. Complete SDK notices also accompany /usr/lib/clyth/sdk.\n')
        f.write((sdk/'THIRD_PARTY_PROVENANCE.md').read_text())
        f.write((sdk/'ExternalLicenses.json').read_text())
        f.write((CONFIG/'notices/Go-LICENSE').read_text())
    # Member timestamps, umask and directory modes are packaging inputs. Never
    # adjust the immutable SDK or its shared Zig toolchain in place.
    for item in sorted(payload.rglob('*'), reverse=True):
        if not item.is_symlink():
            item.chmod(0o755 if item.is_dir() or item.stat().st_mode & 0o111 else 0o644)
        os.utime(item,(ARCHIVE_EPOCH,ARCHIVE_EPOCH),follow_symlinks=False)
    contents = {}
    for item in sorted(prefix.rglob('*')):
        relative = str(item.relative_to(prefix))
        if item.is_symlink():
            contents[relative] = {'link':os.readlink(item)}
        elif item.is_file():
            contents[relative] = {'sha256':sha(item),'mode':item.stat().st_mode & 0o777}
    inventory=share/'payload.json'
    write_json(inventory,contents)
    os.utime(inventory,(ARCHIVE_EPOCH,ARCHIVE_EPOCH))
    return sha(inventory)


def deb(work, payload, name, version):
    # Debian control data exists only during dpkg-deb; it must never enter
    # the RPM or portable payload.
    control=payload/'DEBIAN'
    control.mkdir()
    installed=int(subprocess.check_output(['du','-sk','--apparent-size',payload/'usr']).split()[0])
    (control/'control').write_text(f'''Package: clyth
Version: {version}
Architecture: amd64
Section: devel
Priority: optional
Maintainer: Muhammad H. Ali <mali5820k@users.noreply.github.com>
Installed-Size: {installed}
Depends: bash, python3 (>= 3.11), coreutils, findutils, grep, file, binutils
Recommends: ca-certificates
Description: Clyth native compiler, standard library and language server
 Self-hosted Clyth compiler with a pinned musl toolchain and offline local modules.
''')
    try:
        run([os.getenv('DPKG_DEB','dpkg-deb'), '--root-owner-group', '-Zgzip','-z4',
             '--build',payload,name],cwd=work)
    finally:
        shutil.rmtree(control)


def rpm(work,payload,name,version,rev):
    spec=work/'clyth.spec'
    spec.write_text((CONFIG/'clyth.spec').read_text().replace('@VERSION@',version).replace('@REVISION@',str(rev))
                    .replace('@COMMANDS@','\n'.join('/usr/bin/'+f.name for f in sorted((payload/'usr/bin').iterdir()))))
    top=work/'rpm'
    args=['rpmbuild','-bb','--target','x86_64',spec]
    for setting in (f'_topdir {top}', f'_tmppath {work}', '_buildhost clyth.release', '_rpmformat 4',
                    '_binary_payload w4.gzdio', 'use_source_date_epoch_as_buildtime 1',
                    'build_mtime_policy clamp_to_source_date_epoch'):
        args+=['--define',setting]
    run(args, env=os.environ|{'CLYTH_RELEASE_PAYLOAD':str(payload)})
    products=list((top/'RPMS').rglob('*.rpm'))
    if len(products)!=1:
        raise ValueError('expected exactly one binary RPM')
    products[0].replace(name)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--prepared-tools',type=Path,help='optional directory containing qualification-pinned cdb/ and clythp/ outputs')
    parser.add_argument('--out',type=Path,default=ROOT/'dist/artifacts')
    parser.add_argument('--desktop',type=Path,
                        help='qualified private CDB renderer, fonts, musl display libraries and notices')
    args=parser.parse_args()
    if platform.system()!='Linux' or platform.machine()!='x86_64':
        parser.error('this qualification supports x86-64 Linux V1.0.0')
    baseline=CONFIG/'qualification-v1.0.0.json'
    if not baseline.is_file():
        parser.error('use the source distribution for the requested packaging revision')
    qualification=read_json(baseline)
    os.environ.update({'SOURCE_DATE_EPOCH':str(ARCHIVE_EPOCH),'LC_ALL':'C','TZ':'UTC'})
    WORK.mkdir(parents=True,exist_ok=True)
    scratch = WORK/'tmp'
    scratch.mkdir(exist_ok=True)
    os.environ['TMPDIR'] = str(scratch)
    os.umask(0o022)
    version=(ROOT/'VERSION').read_text().strip()
    pin=(ROOT/'compiler/production-release.txt').read_text().strip()
    release=read_json(ROOT/'tests/release'/qualification['compilerQualification'])
    run(['python3','-B',ROOT/'scripts/verify-release.py'])
    if release['release']!=pin:
        raise SystemExit('distribution requires the selected release qualification')
    run(['sha256sum','--strict','-c',ROOT/'tests/release'/qualification['editorChecksums']],cwd=ROOT)
    dest=args.out.resolve()/f'v{version}'
    dest.parent.mkdir(exist_ok=True,parents=True)
    WORK.mkdir(exist_ok=True,parents=True)
    with tempfile.TemporaryDirectory(dir=WORK) as wd, tempfile.TemporaryDirectory(dir=dest.parent) as output:
        work=Path(wd); out=Path(output); payload=work/'root'
        desktop = args.desktop or WORK/'desktop'
        if args.desktop is None and not desktop.is_dir():
            pinfile = qualification['desktop']
            asset = ROOT/'dist/artifacts/optional'/pinfile['archive']
            if not asset.is_file() or sha(asset)!=pinfile['archiveSha256']:
                raise ValueError(f'provide the qualified desktop archive {asset} or --desktop DIRECTORY')
            desktop = work/'desktop'
            # The hash authenticates the input. Accept relative regular files only.
            with tarfile.open(asset) as packed:
                for member in packed:
                    rel = Path(member.name)
                    if not member.isfile() or rel.is_absolute() or '..' in rel.parts:
                        raise ValueError(f'invalid desktop member {rel}')
                    dest_member = desktop/rel
                    dest_member.parent.mkdir(parents=True,exist_ok=True)
                    with packed.extractfile(member) as src, dest_member.open('xb') as out_file:
                        shutil.copyfileobj(src,out_file)
                    dest_member.chmod(0o755 if member.mode & 0o111 else 0o644)
        inventory=stage(payload,pin,release,args.prepared_tools.resolve() if args.prepared_tools else None,
                        qualification,desktop.resolve())
        base=f'clyth-{version}'
        portable=out/f'{base}-linux-x86_64.tar.gz'
        # Relocate hardlink targets with archive members. Relative symlinks
        # inside the SDK retain their original targets.
        tar_gz(portable,payload,f'flags=rh;s|^usr|{base}|',['usr'])
        source=out/f'{base}-source.tar.gz'
        archive_source(source,work,base)
        restore = read_json(ROOT/'packages/official-sources.lock.json')['sdkSource']
        integration = out/restore['url'].rsplit('/',1)[1]
        tar_gz(integration, ROOT, f'flags=rh;s|^|{base}/|', restore['roots'])
        if sha(integration)!=restore['sha256']:
            raise ValueError('integration sources differ from the restoration lock')
        for row in (ROOT/'tests/release'/qualification['editorChecksums']).read_text().splitlines():
            _, relative = row.split()
            copy(ROOT/relative,out/Path(relative).name)
        rpm_file=out/f'{base}.x86_64.rpm'
        deb_file=out/f'clyth_{version}_amd64.deb'
        rpm(work,payload,rpm_file,version,1)
        deb(work,payload,deb_file,version)
        products=[dict(file=p.name,sha256=sha(p),bytes=p.stat().st_size) for p in sorted(out.iterdir())]
        write_json(out/'manifest.json',dict(schemaVersion=1,version=version,arrayTypeSuffix=True,
            sdk=pin,target=release['native_target'],payloadInventorySha256=inventory,frontendSha256=release['frontend_sha256'],
            toolchain=next((ROOT/'dist/releases'/pin/'zig/x86_64-linux').iterdir()).resolve().name,
            tools=qualification['tools'],ecosystem=qualification['ecosystem'],desktop=qualification['desktop'],
            packageDriver=qualification['packageDriver'],
            distribution='core-sdk', ecosystemSources='separately distributed', officialPackages=qualification['officialPackages'], artifacts=products))
        relocated=work/'manual installation'
        relocated.mkdir()
        run(['tar','-xzf',portable,'-C',relocated])
        run(['python3','-B',ROOT/'tests/release/check-distribution.py',out/'manifest.json',
             '--prefix',relocated/base,'--receipt',work/'portable-verification.json'])
        shutil.copy2(work/'portable-verification.json',out/'portable-verification.json')
        sums=''.join(f'{sha(p)}  {p.name}\n' for p in sorted(out.iterdir()))
        (out/'SHA256SUMS').write_text(sums)
        if dest.exists():
            if (dest/'SHA256SUMS').read_text()!=sums:
                raise SystemExit(f'refusing to replace different release artifacts: {dest}')
            run(['sha256sum','--strict','-c','SHA256SUMS'],cwd=dest)
        else:
            # Use a child for atomic publication; TemporaryDirectory owns output.
            ready=out/'release';ready.mkdir()
            for p in list(out.iterdir()):
                if p!=ready:p.rename(ready/p.name)
            ready.rename(dest)
    print(dest)


if __name__=='__main__':
    main()
