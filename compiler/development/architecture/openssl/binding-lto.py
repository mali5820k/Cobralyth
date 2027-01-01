#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 Muhammad H. Ali
# SPDX-License-Identifier: MIT
"""Optimize a group of C files together and export one checked, native SDK input."""
import argparse
import os
from pathlib import Path
import platform
import subprocess as sp
import sys
import tempfile

def run(*args, **kw):
    sp.run(args, check=True, **kw)

def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--sdk', type=Path, required=True, help='extracted Linux x86-64 SDK')
    ap.add_argument('-o', type=Path, required=True, help='fresh native .o path')
    ap.add_argument('--providers', action='store_true', help='build the SDK binding group from the compiler checkout')
    ap.add_argument('--include', action='append', type=Path, default=[])
    ap.add_argument('--notice', action='append', type=Path, default=[], help='license companion for third-party C sources')
    ap.add_argument('sources', nargs='*', type=Path)
    args = ap.parse_args()
    if args.providers == bool(args.sources):
        ap.error('choose --providers or one or more C source files')
    if platform.system()!='Linux' or platform.machine()!='x86_64':
        ap.error('only Linux x86-64 has been tested')
    sdk = args.sdk.resolve(strict=True)
    tools = (sdk/'bin/clythc').resolve(strict=True).parents[1]/'libexec'
    cc = tools/'zig-c.sh'
    zig = sp.check_output([tools/'resolve-zig.sh'], text=True).strip()
    out = args.o.absolute()
    notice = Path(str(out)+'.licenses.json')
    if out.suffix!='.o' or any(os.path.lexists(p) for p in (out,notice)):
        ap.error('specify an unused .o output and companion path')
    target = 'x86_64-linux-musl'
    with tempfile.TemporaryDirectory(dir=out.parent) as directory:
        work = Path(directory)
        env = dict(os.environ, TMPDIR=directory, CLYTH_ZIG_TARGET=target,
                   CLYTH_PRODUCTION_LTO='thin', ZIG_LOCAL_CACHE_DIR=str(work/'cache'))
        inputs = []
        notices = list(args.notice)
        if args.providers:
            # Leave libssl and libcrypto, including assembly, exactly as shipped.
            # Build missing upstream prerequisites with the normal policy.
            import provider
            os.environ['CLYTH_PRODUCTION_LTO']='off'
            provider.build(cc,target,work,adapter_lto='thin')
            for name in ['libssl.a','libcrypto.a']:
                if (work/name).read_bytes() != (tools.parent/'lib/openssl'/name).read_bytes():
                    raise ValueError('upstream library differs from this SDK: '+name)
            run(zig,'ar','x','libclythssl.a',cwd=work)
            inputs = sorted(work.glob('*.o'))
            if len(inputs)!=5:
                raise ValueError('incomplete binding group')
            notices.extend([work/'openssl.json',sdk/'share/clyth/stdlib/modules/c-crypto/ExternalLicenses.json'])
        else:
            for i,source in enumerate(args.sources):
                if source.suffix!='.c':
                    ap.error('expected a C source file')
                inputs.append(work/f'unit{i}.o')
                run(cc,'-std=c11','-g0','-ffunction-sections','-fdata-sections',
                    *['-I'+str(p.resolve()) for p in args.include],'-c',source.resolve(strict=True),
                    '-o',inputs[-1],env=env)
        for obj in inputs:
            with obj.open('rb') as f:
                if f.read(4)!=b'BC\xc0\xde':
                    raise ValueError('expected LLVM bitcode from the SDK compiler')
        native = work/'linked.o'
        run(zig,'ld.lld','-r','--lto-O2',*inputs,'-o',native)
        run(tools/'audit_no_gnu_abi.sh',native)
        if notices:
            run(sys.executable,'-I','-B',tools/'notices.py',notices[0],work/'notice.json',*notices[1:])
            os.link(work/'notice.json',notice)
        os.link(native,out)

if __name__=='__main__':
    main()
