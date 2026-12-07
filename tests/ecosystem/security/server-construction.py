#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2022 Muhammad H. Ali (mali5820k)
# SPDX-License-Identifier: MIT
"""Fail each compiled TLS module allocation during certificate identity construction."""
import argparse
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
sys.path.insert(0, str(ROOT/'packages/incubator/tlsclient/tests'))
from interop import issue


def check(cli, tls, server, out):
    sdk = cli.parents[1]
    out.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=out) as tmp:
        work = Path(tmp)
        env=os.environ | {'ZIG_GLOBAL_CACHE_DIR':str(out/'.build/zig-global'),
                          'ZIG_LOCAL_CACHE_DIR':str(out/'.build/zig-local')}
        def run(*argv, **opts):
            return subprocess.run(argv, check=True, cwd=work, env=env, **opts)
        issue(work, intermediate=True)
        for name in ('leaf', 'issuer'):
            run('openssl','x509','-in',name+'.pem','-outform','DER','-out',name+'.der')
        dependencies = {name: tls/(name+'.cmod') for name in ('sha256','tlskeys','x25519','x509','tlsrecords','tlsclient')}
        dependencies['tlsserver']=server
        bindings = [arg for name, path in dependencies.items() for arg in ('--module', f'{name}={path}')]
        run(cli,'build',HERE/'identity.clyth',*bindings,'--emit-llvm','identity.ll','-o','identity')
        run('./identity')
        objects=[]
        for name, path in dependencies.items():
            obj = work/(name+'.o')
            with obj.open('wb') as dest:
                run('ar','p',path,'unit.o',stdout=dest)
            objects.append(obj)
        cc=sdk/'libexec/zig-c.sh'
        run(cc,'-O2','-Wno-override-module','-c','identity.ll','-o','identity.o')
        # Observe the complete module closure, including allocations made by
        # the x509 reader and tlsclient framing helpers during construction.
        for obj in objects:
            run('objcopy','--redefine-sym','free=observed_free',
                *[arg for name in ('malloc','calloc','realloc') for arg in
                  ('--redefine-sym',f'{name}=observed_{name}')],obj)
        consumers=[work/'identity.o']
        for name in ('platform.o','standard.o'):
            run('objcopy',sdk/'lib'/name,work/name)
            consumers.append(work/name)
        for obj in consumers:
            run('objcopy','--redefine-sym','free=observed_free',
                '--redefine-sym','realloc=consumer_realloc',obj)
        run(cc,'-O2','-Wl,--gc-sections',*objects,*consumers,sdk/'lib/allocator.o',
            HERE/'module-allocator.c','-pthread','-o','observed')
        def inject(at):
            result=subprocess.run([work/'observed'],cwd=work,capture_output=True,timeout=15,
                                  env=os.environ|{'CLYTH_FAIL_MODULE_ALLOCATION':str(at)})
            match=re.search(rb'module allocations=(\d+) injected=(\d+) live=(\d+)',result.stderr)
            if not match or result.returncode != (9 if at else 0) or match.groups()[1:] != (
                    b'1' if at else b'0', b'0'):
                raise RuntimeError(f'allocation {at}, exit {result.returncode}, {result.stderr!r}')
            return int(match[1])
        count=inject(0)
        assert count>0
        for ordinal in range(1,count+1):
            inject(ordinal)
        (out/'construction.json').write_text(json.dumps(dict(
            checked='TLS module-closure allocation calls during leaf plus intermediate identity construction',
            allocationOrdinals=count,typedAllocationFailureObserved=True,liveTrackedStorageAtExit=0,
            observer='Test-only symbol redirection; unchanged compiled module instructions and production allocator.'),indent=2)+'\n')


if __name__ == '__main__':
    p=argparse.ArgumentParser(description=__doc__)
    for name in ('compiler','tls','server','out'):
        p.add_argument('--'+name, type=Path, required=True)
    args=p.parse_args()
    check(args.compiler.resolve(), args.tls.resolve(), args.server.resolve(), args.out.resolve())
