#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 Muhammad H. Ali
# SPDX-License-Identifier: MIT
"""Build the native Linux ARM64 compiler from a clean architecture build tree.

Use an x86_64 host toolchain and QEMU for the two native frontend generations.
No emulation prefix is installed. Supply the independently maintained stdlib.
"""
import argparse, json, os, re, shutil, subprocess, sys
from pathlib import Path
from build import link_frontend, digest, write_json, ROOT, HERE

TARGET='aarch64-linux-musl'
ZIG='zig-aarch64-linux-0.16.0'
ZIG_SHA='ea4b09bfb22ec6f6c6ceac57ab63efb6b46e17ab08d21f69f3a48b38e1534f17'

def run(*args):
    subprocess.run(args,check=True)


def contracts(header):
    # Reuse the host seed's exact trusted operation table.
    rows=[x.split() for x in (ROOT/'compiler/seed/foreign.tsv').read_text().splitlines()
          if x and not x.startswith('#')]
    if not rows or not all(len(x)==2 and all(re.fullmatch(r'[a-zA-Z_]\w*',i) for i in x) for x in rows):
        raise ValueError("invalid foreign contract table")
    data=','.join('{'+','.join(json.dumps(n) for n in row)+'}' for row in rows)
    header.write_text('static const char *const names[][2]={'+data+'};\n'
        'int clyth_contractCount(void){return sizeof names / sizeof names[0];}\n'
        'int clyth_contractByte(int p,int role,int i){if(p<0||p>=clyth_contractCount()||role<0||role>1||i<0)return -1;'
        'const char *s=names[p][role];return (unsigned)i<__builtin_strlen(s)?(unsigned char)s[i]:-1;}\n')


def cross_driver(sdk):
    path=sdk/'libexec/clythc-core'
    original=path.read_text()
    data=re.sub(r'^case "\$\(uname -m\)".*','arch=aarch64',original,flags=re.M)
    data=re.sub(r'^export CLYTH_ZIG=.*','unset CLYTH_ZIG',data,flags=re.M)
    data=data.replace('"$prefix/libexec/frontend" "', 'qemu-aarch64-static "$prefix/libexec/frontend" "')
    if data.count('qemu-aarch64-static')!=2 or 'unset CLYTH_ZIG' not in data:
        raise ValueError("unexpected frontend driver")
    path.write_text(data)
    return path,original


def generate(src,stdlib,out):
    host=src/'clyth-experimental'
    work=out/'work'
    work.mkdir(parents=True)
    sdk=out/'compiler'
    shutil.copytree(host,sdk,symlinks=True,ignore=shutil.ignore_patterns('host-bootstrap-receipt.json','clythp'))
    cc=host/'libexec/zig-c.sh'
    lib=sdk/'lib'
    run(sys.executable,'-B',HERE/'openssl/provider.py',cc,TARGET,lib/'openssl')
    native=src/'target-inputs'
    mi=ROOT/'third-party/mimalloc'
    contracts(work/'foreign.h')
    run(cc,'-g0','-DNDEBUG','-DMI_STATIC_LIB','-DMI_MALLOC_OVERRIDE','-DMI_DEFAULT_PAGE_FULL_RETAIN=0',
        '-DMI_ARENA_SLICE_SHIFT=15','-DMI_DEFAULT_ARENA_RESERVE=131072','-DMI_OPT_FREE_SMALL=0',
        '-I',mi/'include','-I',mi/'src','-ffunction-sections','-fdata-sections','-c',
        ROOT/'runtime/allocator.c','-o',lib/'allocator.o')
    run(cc,'-g0','-include',work/'foreign.h','-ffunction-sections','-fdata-sections','-DCLYTH_TYPED_EXCEPTIONS',
        '-I',native/'runtime','-c',native/'runtime/seed-platform.c','-o',lib/'platform.o')
    run(sys.executable,'-B',HERE/'target-library.py','--build-target-library',native,cc,TARGET,'1.1.0',work/'runtime')
    # Use the target's native object but the distribution's actual prelude.
    (work/'runtime-root').mkdir()
    (work/'runtime-root/target-library.json').symlink_to('../runtime/manifest.json')
    run(sys.executable,'-B',stdlib/'build-target.py','--sdk',work/'runtime-root','--out',work/'public')
    target=sdk/'targets/stdlib/1.1.0'
    shutil.copytree(work/'public',target,dirs_exist_ok=True)
    pin=digest(sdk/'target-library.json')
    write_json(sdk/'target-approvals.json',[pin])
    frontend=sdk/'libexec/frontend'
    run(cc,'-s','-g0','-Wno-override-module','-Wl,--gc-sections',src/'frontend.target.ll',HERE/'target-prelude.c',
        lib/'platform.o',lib/'standard.o',lib/'allocator.o','-o',frontend)
    path,native_driver=cross_driver(sdk)
    try:
        stages=[]
        for generation in (2,3):
            ir=work/f'generation-{generation}.ll'
            run(sdk/'bin/clythc','emit-llvm',src/'selfhost','-o',ir)
            link_frontend(run,cc,lib,ir,frontend)
            stages.append(dict(generation=generation,llvm=digest(ir),frontend=digest(frontend)))
            print(stages[-1],flush=True)
        if any(stages[0][key]!=stages[1][key] for key in ('llvm','frontend')):
            raise ValueError("native ARM64 generations did not converge")
        receipt=json.loads((host/'bootstrap-receipt.json').read_bytes())
        write_json(sdk/'bootstrap-receipt.json',dict(compilerSources=receipt['compilerSources'],
            release='v1.1.0',target=TARGET,defaultTargetManifestSha256=pin,allocatorSha256=digest(lib/'allocator.o'),
            frontendSha256=digest(frontend),platformSha256=digest(lib/'platform.o'),converged=True,stages=stages,
            hostFrontendSha256=digest(host/'libexec/frontend'),execution='QEMU user mode, cross-linked with Zig'))
    finally:
        path.write_text(native_driver)


if __name__=='__main__':
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--architecture-build',type=Path,required=True)
    ap.add_argument('--stdlib',type=Path,required=True)
    ap.add_argument('--out',type=Path,required=True)
    args=ap.parse_args()
    os.environ.update(CLYTH_ZIG_TARGET=TARGET,CLYTH_PRODUCTION_LTO='off')
    generate(args.architecture_build.resolve(),args.stdlib.resolve(),args.out.resolve())
