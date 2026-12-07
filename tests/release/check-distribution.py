#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2022 Muhammad H. Ali (mali5820k)
# SPDX-License-Identifier: MIT
"""Check installed FHS or relocated portable contents and exercise both native binaries."""
from pathlib import Path
import argparse
import hashlib
import json
import os
import subprocess
import tempfile


def digest(p):
    with p.open('rb') as stream:
        return hashlib.file_digest(stream,'sha256').hexdigest()


def notice_ids(path):
    return {row['id'] for row in json.loads(path.read_bytes())['components']}


def static_tool_paths(prefix, manifest):
    members = ['bin/cdb', 'bin/cdb-gui',
               'lib/clyth/clythp/bin/clythp', 'lib/clyth/clythp/libexec/clythp-core',
               f"lib/clyth/releases/{manifest['sdk']}/libexec/frontend"]
    if manifest.get('distribution')=='core-sdk':
        members.append('bin/cdb-session-host')
    else:
        members.extend(['bin/http-workers','bin/serial-session'])
    if manifest.get('tlsPayload'):
        members.extend(['lib/clyth/tlsserver/tls-signer', 'lib/clyth/tlsserver/https-service'])
    for relative in members:
        path = prefix / relative
        elf = subprocess.check_output(['readelf', '-W', '-l', '-d', path],
                                      text=True, env=os.environ | {'LC_ALL': 'C'})
        if 'INTERP' in elf or '(NEEDED)' in elf:
            raise ValueError(f'expected a static native executable: {relative}')
    return members


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('manifest',type=Path)
    parser.add_argument('--prefix',type=Path,default=Path('/usr'))
    parser.add_argument('--receipt',type=Path,required=True)
    args=parser.parse_args()
    manifest=json.loads(args.manifest.read_text())
    prefix=args.prefix.resolve()
    inventory=prefix/'share/clyth/payload.json'
    if digest(inventory)!=manifest['payloadInventorySha256']:
        raise ValueError('changed payload inventory')
    entries=json.loads(inventory.read_bytes())
    for rel,expected in entries.items():
        path=prefix/rel
        if 'link' in expected:
            assert os.readlink(path)==expected['link'] and path.resolve(strict=True).is_relative_to(prefix), rel
        else:
            assert not path.is_symlink() and path.is_file() and digest(path)==expected['sha256'], rel
            assert path.stat().st_mode & 0o777==expected['mode'], rel
    cli=prefix/'bin/clythc'
    if manifest.get('packageDriver') or manifest.get('packagingRevision',0)>=6:
        package_sdk = cli.resolve().parents[1]
        release_sdk = prefix/'lib/clyth/releases'/manifest['sdk']
        assert package_sdk.name == release_sdk.name
        for item in release_sdk.iterdir():
            if item.name != 'bin':
                assert (package_sdk/item.name).samefile(item)
    metadata=json.loads(subprocess.check_output([cli,'--metadata']))
    assert metadata['frontendSha256']==manifest['frontendSha256']
    if manifest.get('ecosystem'):
        assert metadata['release']==manifest['sdk']
    packageRangeLock=False
    static_tools=[]
    upstream_checks={}
    with tempfile.TemporaryDirectory(prefix='clyth package test ') as tmp:
        work=Path(tmp)
        (work/'app.clyth').write_text('int32 main() { vector<int32> v=new vector<int32>(); v.push(42); return v[0]-42; }\n')
        subprocess.run([cli,'build','app.clyth','-o','app'],cwd=work,check=True)
        subprocess.run([work/'app'],cwd=work,check=True)
        assert (work/'app.licenses.json').is_file()
        binary=digest(work/'app')
        if manifest.get('arrayTypeSuffix'):
            example = prefix/'share/clyth/examples/array-types/main.clyth'
            subprocess.run([cli,'build',example,'-o',work/'arrays'],cwd=work,check=True)
            subprocess.run([work/'arrays'],cwd=work,check=True)
            subprocess.run(['python3','-B',Path(__file__).with_name('check-editor.py'),work/'editor',
                            '--compiler',cli,'--lsp',prefix/'bin/clyth-lsp','--language-gates'],check=True)
        def frame(method,params,seq=None):
            record=dict(jsonrpc='2.0',method=method,params=params)
            if seq is not None:record['id']=seq
            body=json.dumps(record).encode()
            return b'Content-Length: '+str(len(body)).encode()+b'\r\n\r\n'+body
        msgs=frame('initialize',{'capabilities':{}},1)+frame('initialized',{})+frame('shutdown',None,2)+frame('exit',None)
        reply=subprocess.run([prefix/'bin/clyth-lsp'],input=msgs,capture_output=True,timeout=10,check=True,
                             env=os.environ|{'CLYTH_LSP_COMPILER':str(cli)},cwd=work).stdout
        assert b'"capabilities"' in reply and b'"id":2' in reply,reply[:300]
        tools=[]
        if manifest.get('ecosystem'):
            for command, arguments in [('clythp',['--version']),('cdb',['--help']),
                                       ('cdb-record',['--help']),('cdb-build-debug',['--help'])]:
                subprocess.run([prefix/'bin'/command,*arguments],cwd=work,check=True,capture_output=True)
                tools.append(command)
            if manifest.get('distribution')=='core-sdk' or manifest.get('packagingRevision',0)>=3:
                registry=work/'local registry'
                registry.mkdir()
                fixture_hash='a'*64
                rows=[f"units@1.{minor}.0\t{fixture_hash}\t{fixture_hash}\t-" for minor in [9,10]]
                (registry/'index').write_text('clythp-index-v2\n'+'\n'.join(rows)+'\n')
                subprocess.run([prefix/'bin/clythp','--registry',registry,'lock','units@^1.0.0',
                                '-o',work/'app.lock'],cwd=work,check=True)
                assert (work/'app.lock').read_text()=='clythp-index-v1\n'+rows[1]+'\n'
                if manifest.get('distribution')=='core-sdk':
                    for absent in ('share/clyth/registry','share/clyth/packages','bin/http-workers','bin/serial-session',
                                   'lib/clyth/tlsserver','share/clyth/modules/gui.cmod','share/clyth/modules/web.cmod'):
                        assert not (prefix/absent).exists(), absent
                    assert {p.name for p in (prefix/'share/clyth/modules').iterdir()}=={'cdb.cmod','cdb.cmod.licenses.json'}
                    for part in ('net.clyth','json.clyth','file.clyth','thread.clyth','collections/map.clyth'):
                        assert (prefix/'share/clyth/stdlib'/part).is_file()
                    subprocess.run([prefix/'bin/cdb-desktop','--check'],check=True,cwd=work,capture_output=True)
                    tool=prefix/'lib/clyth/cdb-desktop'
                    assert (tool/'ExternalLicenses.json').is_file() and (tool/'libexec/graphics').is_file()
                    assert 'gui@0.2.0' in notice_ids(prefix/'share/licenses/clyth/tools/cdb-gui.licenses.json')
                    sample=prefix/'share/clyth/examples/cdb-workshop/invoice.clyth'
                    module=prefix/'share/clyth/modules/cdb.cmod'
                    subprocess.run([cli,'build',sample,'--module',f'cdb={module}','-o',work/'invoice'],cwd=work,check=True)
                    output=subprocess.check_output([work/'invoice','session.cdbt','4'],cwd=work,text=True)
                    assert output.strip()=='Invoice total: 30'
                    assert '21 valid events' in subprocess.check_output([prefix/'bin/cdb','verify',work/'session.cdbt'],text=True)
                    # An empty SDK install can resolve and sync its first user package entirely offline.
                    source=work/'meter'
                    source.mkdir()
                    (source/'meter.clyth').write_text('int32 readMeter() { return 7; }\n')
                    (source/'sources.txt').write_text('meter.clyth\n')
                    (source/'LICENSE').write_bytes((prefix/'share/licenses/clyth/LICENSE').read_bytes())
                    (source/'package.json').write_text(json.dumps(dict(name='meter',version='0.1.0',license='MIT',
                        credits=['Clyth release validation'],dependencies=[])))
                    client=prefix/'bin/clythp'
                    local=work/'offline store'
                    subprocess.run([client,'--registry',local,'publish',source],cwd=work,check=True,capture_output=True)
                    subprocess.run([client,'--registry',local,'lock','meter@0.1.0','-o',work/'local.lock'],cwd=work,check=True)
                    subprocess.run([client,'--offline','--registry',local,'sync',work/'local.lock','--dest',work/'vendor'],cwd=work,check=True)
                    subprocess.run([cli,'build-module',work/'vendor/current/meter@0.1.0','--name','meter','-o',work/'meter.cmod'],cwd=work,check=True)
                    if manifest.get('packageDriver') or manifest.get('packagingRevision',0)>=6:
                        check_locked_build(prefix, work, local)
                else:
                    store=prefix/'share/clyth/registry/clyth-repo-store.json'
                    client=prefix/'bin/clythp'
                    subprocess.run([client,'--registry',store,'lock','sha256@^0.1.0','-o',work/'sha.lock'],
                                   cwd=work,check=True)
                    modules_dir=work/'offline package'
                    subprocess.run([client,'--offline','--registry',store.parent,'sync',work/'sha.lock','--dest',modules_dir],
                                   cwd=work,check=True)
                    subprocess.run([cli,'build-module',modules_dir/'current/sha256@0.1.0','--name','sha256',
                                    '-o',work/'sha256.cmod'],cwd=work,check=True)
                    identifiers=notice_ids(work/'sha256.cmod.licenses.json')
                    assert {'sha256@0.1.0','mbedtls-sha256'}<=identifiers
                static_tools=static_tool_paths(prefix,manifest)
                package_manager=prefix/'lib/clyth/clythp'
                upstream_checks={'registryTransport': 'openssl' in notice_ids(package_manager/'bin/clythp.licenses.json'),
                                 'packageCore': {'monocypher-blake2b','mbedtls-sha256'} <= notice_ids(package_manager/'libexec/clythp-core.licenses.json'),
                                 'plainApplication': 'openssl' not in notice_ids(work/'app.licenses.json')}
                if manifest.get('tlsPayload'):
                    secure=prefix/'lib/clyth/tlsserver'
                    upstream_checks['privateSigner']='openssl' in notice_ids(secure/'tls-signer.licenses.json')
                    app_ids=notice_ids(secure/'https-service.licenses.json')
                    upstream_checks['nativeTlsApplication']=('openssl' not in app_ids
                        and {'tlsserver@0.1.0','monocypher-x25519','mbedtls-sha256','h2o'}<=app_ids)
                    assert (secure/'notices/openssl-original-notices.tar.gz').is_file()
                packageRangeLock=True
            # Resolve both notice-carrying modules inside the installed prefix.
            if manifest.get('distribution')!='core-sdk':
                modules=prefix/'share/clyth/modules'
                subprocess.run([cli,'build',prefix/'share/clyth/packages/http/examples/hello.clyth',
                                '--module',f'h2wire={modules}/h2wire.cmod','--module',f'web={modules}/web.cmod',
                                '-o',work/'hello-http'],cwd=work,check=True)
                assert (work/'hello-http.licenses.json').is_file()
                if upstream_checks:
                    upstream_checks['h2oApplication']='h2o' in notice_ids(work/'hello-http.licenses.json')
            if upstream_checks:
                assert all(upstream_checks.values()), upstream_checks
    receipt=dict(sdk=manifest['sdk'],payloadEntries=len(entries),nativeExecutableSha256=binary,
        ecosystemCommands=tools,packageRangeLock=packageRangeLock,staticNativeTools=static_tools,noticeChecks=upstream_checks,lspInitializeAndShutdown=True,generatedLicenseCompanion=True,nativeExit=0)
    if manifest.get('packageDriver') or manifest.get('packagingRevision', 0)>=6:
        receipt['lockedProjectChecks']=['transitive module discovery','installed source integrity','original notices',
            'deterministic offline rebuild','verification preserves active selection','legacy source compiler constraint']
    args.receipt.write_text(json.dumps(receipt,indent=2)+'\n')


def check_locked_build(prefix, work, local):
    client, compiler = prefix/'bin/clythp', prefix/'bin/clythc'
    def run(*args, check=True):
        return subprocess.run(args, cwd=work, check=check, text=True, capture_output=True)
    package = work/'scale'
    package.mkdir()
    (package/'scale.clyth').write_text('import meter\nint32 scaled() { return readMeter()*6; }\n')
    (package/'sources.txt').write_text('scale.clyth\n')
    (package/'LICENSE').write_bytes((work/'meter/LICENSE').read_bytes())
    (package/'package.json').write_text(json.dumps(dict(name='scale',version='1.0.0',license='MIT',
        credits=['Clyth release validation'],dependencies=['meter@^0.1.0'],compiler='1.0.0')))
    run(client,'--registry',local,'publish',package)
    run(client,'--registry',local,'lock','scale@1.0.0')
    run(client,'--offline','--registry',local,'sync','clyth.lock')
    (work/'use.clyth').write_text('import scale\nint32 main() { return scaled()-42; }\n')
    locked = Path(run(client,'verify','clyth.lock').stdout.strip())
    if not locked.is_absolute():
        locked = work/locked
    # Select an older, different closure in the same store. An explicit project
    # lock must take precedence and compiling it must never change current.
    run(client,'--offline','--registry',local,'sync','local.lock')
    before = os.readlink(work/'.clythp/current')
    run(compiler,'build','use.clyth','-o','locked program')
    run(work/'locked program')
    assert {'scale@1.0.0','meter@0.1.0'} <= notice_ids(work/'locked program.licenses.json')
    assert os.readlink(work/'.clythp/current') == before
    run(compiler,'check','use.clyth')
    run(compiler,'build','use.clyth','-o','offline program')
    assert digest(work/'locked program') == digest(work/'offline program')
    (locked/'meter@0.1.0/meter.clyth').write_text('int32 readMeter() { return 8; }\n')
    failure = run(compiler,'build','use.clyth','-o','unsafe program',check=False)
    assert failure.returncode and 'installed package was changed' in failure.stderr
    assert not (work/'unsafe program').exists()
    # Legacy directory-index locks have no compiler column. The archive's
    # own compatibility declaration remains binding on install.
    meta = json.loads((package/'package.json').read_bytes())
    meta.update(name='future', dependencies=[], compiler='2.0.0')
    (package/'package.json').write_text(json.dumps(meta))
    run(client,'--registry',local,'publish',package)
    run(client,'--registry',local,'lock','future@1.0.0','-o','future.lock')
    incompatible = run(client,'--offline','--registry',local,'sync','future.lock',check=False)
    assert incompatible.returncode and 'incompatible Clyth SDK requirement' in incompatible.stderr
    assert os.readlink(work/'.clythp/current') == before


if __name__=='__main__':
    main()
