#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 Muhammad H. Ali
# SPDX-License-Identifier: MIT
"""Build the same pinned OpenSSL source for the target SDK and package manager."""
from pathlib import Path
import hashlib
import json
import os
import runpy
import shutil
import subprocess
import sys
import tempfile
import tarfile

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[3]
NOTICE = json.loads((HERE/'notice.json').read_bytes())
SOURCE, = NOTICE['vendoredFiles']
ARCHIVE = ROOT / SOURCE['path']


def run(*args, **kw):
    subprocess.run(args, check=True, **kw)


def build(driver, target, dest, *, adapter_lto='off'):
    if target not in ('x86_64-linux-musl', 'aarch64-linux-musl', 'arm-linux-musleabihf'):
        raise ValueError('unsupported TLS target')
    with ARCHIVE.open('rb') as f:
        if hashlib.file_digest(f, 'sha256').hexdigest() != SOURCE['sha256']:
            raise ValueError('OpenSSL source differs from the licensed release')
    base = os.environ.get('CLYTH_OPENSSL_BUILD')
    out = (Path(base).resolve() if base else ROOT/'.build/openssl-4.1.1') / ('ossl-'+target.split('-')[0])
    if not (out/'SHA256SUMS').is_file():
        run('bash', HERE/'build.sh', ARCHIVE, out, driver, target)
    run('sha256sum', '--strict', '-c', 'SHA256SUMS', cwd=out)
    env = dict(os.environ, CLYTH_ZIG_TARGET=target, CLYTH_PRODUCTION_LTO=adapter_lto)
    prefix = out/'prefix'
    dest.mkdir(parents=True, exist_ok=True)
    for name in ('libssl.a','libcrypto.a'):
        shutil.copyfile(prefix/'lib'/name, dest/name)
    with tempfile.TemporaryDirectory(dir=dest) as tmp:
        obj = Path(tmp)/'stream.o'
        run(driver, '-std=c11', '-O2', '-g0', '-ffunction-sections', '-fdata-sections',
            '-Wall', '-Wextra', '-Werror', '-I', prefix/'include', '-c', HERE/'stream.c', '-o', obj, env=env)
        # Never retain a host object when producing a cross-target SDK.
        sources = HERE/'primitive-sources.tar.gz'
        if hashlib.sha256(sources.read_bytes()).hexdigest() != 'fe92acf935cf0ed4e17bb1bdd552e40e6bb4af616fd130ca813fc444a794ee35':
            raise ValueError('unexpected crypto source archive')
        with tarfile.open(sources) as archive:
            archive.extractall(tmp, filter='data')
        folder = Path(tmp)
        mbed = folder/'mbedtls'
        mono = folder/'monocypher'
        (folder/'sha-config.h').write_text('#define MBEDTLS_SHA256_C\n')
        objects = [obj]
        for source in (HERE/'crypto.c', mbed/'library/sha256.c', mbed/'library/platform_util.c', mono/'monocypher.c'):
            target_obj = folder/(source.stem+'.o')
            run(driver,'-std=c11','-O2','-g0','-ffunction-sections','-fdata-sections',
                '-Wall','-Wextra','-Werror','-I',prefix/'include','-I',mbed/'include',
                '-I',mono,'-I',folder,'-DMBEDTLS_CONFIG_FILE="sha-config.h"',
                '-c',source,'-o',target_obj,env=env)
            objects.append(target_obj)
        archive = ['ar']
        if adapter_lto == 'thin':
            archive = [subprocess.check_output([driver.parent/'resolve-zig.sh'], text=True).strip(), 'ar']
        run(*archive, 'rcsD', Path(tmp)/'libclythssl.a', *objects)
        (Path(tmp)/'libclythssl.a').replace(dest/'libclythssl.a')
    (dest/'openssl.json').write_text(json.dumps(dict(schemaVersion=1,components=[NOTICE]),sort_keys=True,indent=2)+'\n')
    return prefix


def package_manager(sdk, target, pm):
    cc = sdk/'libexec/zig-c.sh'
    lib = sdk/'lib/openssl'
    # Compile the package client against the very same headers as the SDK.
    with tempfile.TemporaryDirectory(dir=pm) as tmp:
        prefix = build(cc, target, Path(tmp))
        for name in ('libssl.a','libcrypto.a','libclythssl.a'):
            if (lib/name).read_bytes() != (Path(tmp)/name).read_bytes():
                raise ValueError('provider differs from staged SDK: '+name)
        native = ROOT/'ecosystem/clythp/native'
        run(cc,'-std=c11','-Wall','-Wextra','-Werror','-s','-g0','-DCLYTHP_TLS','-I',prefix/'include',
            native/'session.c',native/'tls.c',lib/'libssl.a',lib/'libcrypto.a','-ldl',sdk/'lib/allocator.o',
            '-pthread','-o',pm/'bin/clythp',env=dict(os.environ,CLYTH_ZIG_TARGET=target))
    notices = pm/'share/licenses/clythp'
    runpy.run_path(str(native/'notices.py'))['notices'](notices,NOTICE)
    run(sys.executable,'-B',sdk/'libexec/notices.py',sdk/'ExternalLicenses.json',
        pm/'bin/clythp.licenses.json',notices/'openssl.json')


if __name__ == '__main__':
    if sys.argv[1]=='--package-manager':
        package_manager(Path(sys.argv[2]),sys.argv[3],Path(sys.argv[4]))
    else:
        build(Path(sys.argv[1]),sys.argv[2],Path(sys.argv[3]))
