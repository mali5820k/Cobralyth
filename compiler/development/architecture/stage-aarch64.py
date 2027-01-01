#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 Muhammad H. Ali
# SPDX-License-Identifier: MIT
"""Assemble a relocatable ARM64 CLI SDK without host ELF files or QEMU."""
import argparse, json, os, re, runpy, shutil, subprocess, sys, tarfile
from pathlib import Path
from build import digest, HERE, ROOT, write_json
from stdlib_driver import integrate, build_commands, build_modules

lib=runpy.run_path(str(HERE/'build-aarch64.py'))
run=lib['run']
target=lib['TARGET']

def debug_tools(prefix,sdk,work):
    # Install just the CLI and the checked source mapper. Desktop, replay
    # workshop and optimized x86-specific symbol helpers are not ARM tools.
    compiler=sdk/'bin/clythc'
    root=prefix/'share/clyth/stdlib'
    tools=root/'modules/clyth-cdb/tools'
    modules=root/'compiled'
    cli=tools/'cdb_cli'
    ir=work/'arm-cdb.ll'
    exe=prefix/'bin/cdb'
    deps=['clyth-cdb','clyth-cli']
    flags=[v for n in deps for v in ('--module', n+'='+str(modules/(n+'.cmod')))]
    subprocess.run([compiler,'build',cli,'--no-packages',*flags,'--emit-llvm',ir,'-o',exe],
                   cwd=work,check=True)
    # Only the symbol rewrite is machine-specific when cross-linking.
    adapter=work/'adapter'
    adapter.mkdir()
    shutil.copy2(cli/'linux.c',adapter/'linux.c')
    script=(cli/'link.sh').read_text()
    if script.count('\nobjcopy --redefine-sym')!=1:
        raise ValueError('unexpected CLI linker')
    (adapter/'link.sh').write_text(script.replace('\nobjcopy --redefine-sym','\nllvm-objcopy --redefine-sym'))
    run('bash',adapter/'link.sh',compiler,ir,exe,*(modules/(n+'.cmod') for n in deps))
    mapper=prefix/'bin/cdb-build-debug'
    shutil.copy2(ROOT/'ecosystem/cdb/dwarf/build.py',mapper)
    mapper.chmod(0o755)
    for name in ('target-selection','debug-imports','native','standalone','inspect','modules',
                 'live-ui','process','attachable','target-debug'):
        data=(HERE/('cdb-'+name+'.patch')).read_text()
        for section in re.split(r'(?m)(?=^--- a/)',data):
            if section.startswith('--- a/bin/cdb-build-debug\n'):
                subprocess.run(['patch','--batch','-p1','--fuzz=0'],input=section,text=True,cwd=prefix,check=True)
    helper=prefix/'lib/clyth/cdb'
    helper.mkdir()
    for name in ('embedded.py','cdb_symbols.py','channel.c'):
        shutil.copy2(HERE/'cdb'/name,helper/name)


def record_sdk(prefix):
    # Use the same path, mode and file identity checks as the x86 packages.
    stage_tools=runpy.run_path(str(HERE/'stage-sdk.py'))
    sdk=next((prefix/'lib/clyth/releases').iterdir())
    proof=json.loads((sdk/'bootstrap-receipt.json').read_bytes())
    share=prefix/'share/clyth'
    write_json(share/'v1.1.0.json',dict(
        release='v1.1.0',target=target,edition='command-line',
        sdk=sdk.name,frontendSha256=proof['frontendSha256'],stages=proof['stages'],
        targetSha256=digest(sdk/'target-library.json'),
        lspSha256=digest(prefix/'bin/clyth-lsp'),cliSha256=digest(prefix/'bin/clyth'),
        debuggerSha256=digest(prefix/'bin/cdb'),clythpSha256=digest(prefix/'bin/clythp'),
        standardModulesSha256=digest(share/'stdlib/modules.json'),
        toolchainArchiveSha256=lib['ZIG_SHA'],execution=proof['execution']))
    write_json(share/'payload.json',stage_tools['inventory'](prefix,{'share/clyth/payload.json'}))


def stage(src,stdlib,store,archive,output):
    if digest(archive)!=lib['ZIG_SHA']:
        raise ValueError('unexpected ARM64 Zig archive')
    receipt=json.loads((src/'compiler/bootstrap-receipt.json').read_bytes())
    frontend=receipt['frontendSha256']
    if (receipt['target']!=target or not receipt['converged'] or
            frontend!=digest(src/'compiler/libexec/frontend') or
            receipt['defaultTargetManifestSha256']!=digest(src/'compiler/target-library.json')):
        raise ValueError('ARM64 frontend or target does not match the bootstrap receipt')
    output.mkdir()
    work=output/'build'
    work.mkdir()
    prefix=output/'clyth-1.1.0'
    private=prefix/'lib/clyth'
    sdk=private/'releases'/('clyth-v1.1.0-'+frontend)
    share=prefix/'share/clyth'
    (prefix/'bin').mkdir(parents=True)
    stage_tools=runpy.run_path(str(HERE/'stage-sdk.py'))
    stage_tools['copy_compiler'](src/'compiler',sdk)
    shutil.copytree(stdlib,share/'stdlib',ignore=shutil.ignore_patterns('.git','.build','artifacts','__pycache__','objects'))
    shutil.copy2(ROOT/'LICENSE',prefix/'LICENSE')
    shutil.copy2(src/'lsp/clyth-lsp',prefix/'bin/clyth-lsp')
    integrate(sdk)
    (prefix/'bin/clythc').symlink_to('../lib/clyth/releases/'+sdk.name+'/bin/clythc')
    compiler=sdk/'bin/clythc'
    cc=sdk/'libexec/zig-c.sh'
    path,real_driver=lib['cross_driver'](sdk)
    try:
        build_commands(prefix,sdk,work,target)
        build_modules(share,sdk,store,work)
        debug_tools(prefix,sdk,work)
        pm=private/'clythp'
        (pm/'bin').mkdir(parents=True)
        (pm/'libexec').mkdir()
        run(sys.executable,'-B',HERE/'build-clythp-core.py','--compiler',compiler,
            '--official-store',store,'--work',work/'core')
        for part in ('clythp-core','clythp-core.target.json','clythp-core.licenses.json'):
            shutil.copy2(work/'core'/part,pm/'libexec'/part)
        run(sys.executable,'-B',HERE/'openssl/provider.py','--package-manager',sdk,target,pm)
        shutil.copy2(ROOT/'LICENSE',pm/'LICENSE')
        (sdk/'bin/clythp').symlink_to('../../../clythp/bin/clythp')
        (prefix/'bin/clythp').symlink_to('../lib/clyth/clythp/bin/clythp')
    finally:
        path.write_text(real_driver)
    if not (sdk/'zig').is_symlink():
        raise ValueError('unexpected host toolchain location')
    (sdk/'zig').unlink()
    with tarfile.open(archive) as bundle:
        bundle.extractall(sdk/'zig/aarch64-linux',filter='data')
    # Refuse host paths and foreign binaries in the assembled tools.
    for p in prefix.rglob('*'):
        if p.is_symlink():
            if p.readlink().is_absolute() or not p.resolve(strict=True).is_relative_to(prefix):
                raise ValueError('nonrelocatable link '+str(p))
        elif p.is_file():
            with p.open('rb') as f:head=f.read(20)
            if head.startswith(b'\x7fELF') and head[18:20]!=b'\xb7\0':
                raise ValueError('unexpected executable architecture '+str(p))
    record_sdk(prefix)
    write_json(output/'compiler.json',receipt)
    print(prefix)

if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    for key in ('arm','stdlib','store','zig','output'):
        parser.add_argument('--'+key,type=Path,required=True)
    args=parser.parse_args()
    os.environ.update(CLYTH_ZIG_TARGET=target,CLYTH_PRODUCTION_LTO='off')
    stage(*(p.resolve() for p in vars(args).values()))
