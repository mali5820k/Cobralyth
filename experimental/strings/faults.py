# SPDX-FileCopyrightText: 2022 Muhammad H. Ali (mali5820k)
# SPDX-License-Identifier: MIT
"""Verify complete native destruction on every allocation edge of projected strings."""
import argparse
import json
import os
from pathlib import Path
import re
import subprocess

ROOT = Path(__file__).resolve().parents[2]
parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument('cli', type=Path)
parser.add_argument('output', type=Path)
args = parser.parse_args()
cli = args.cli.resolve()
sdk = cli.parents[1]
out = args.output.resolve()
out.mkdir(exist_ok=False, parents=True)
tmp = out/'tmp'
tmp.mkdir()
env = dict(os.environ, TMPDIR=str(tmp), ZIG_GLOBAL_CACHE_DIR=str(ROOT/'.build/clythc/zig-global'),
           ZIG_LOCAL_CACHE_DIR=str(ROOT/'.build/clythc/zig-local'), CLYTH_ZIG_STATIC='1',
           CLYTH_ZIG_TARGET='x86_64-linux-musl', CLYTH_ZIG=str(next((sdk/'zig/x86_64-linux').glob('*/zig'))))
cc = sdk/'libexec/zig-c.sh'

def run(*cmd):
    subprocess.run(cmd, cwd=ROOT, env=env, check=True, capture_output=True)

def intercept(src, dest):
    renames=[]
    for key in ('malloc','calloc','realloc','free'):
        prefix = '__wrap_descriptor_' if key in ('malloc','calloc') else '__wrap_'
        renames += ['--redefine-sym', f'{key}={prefix}{key}']
    run('objcopy', *renames, src, dest)

run(cc, '-O2','-g0','-c', ROOT/'tests/conformance/audit.c','-o',out/'audit.o')
for part in ('platform','standard'):
    intercept(sdk/f'lib/{part}.o', out/f'{part}.o')
rows=[]
for source in ('experimental/strings/projected-search.clyth','experimental/strings/snapshot-argument.clyth',
               'experimental/containers/tests/public-text.clyth','experimental/containers/tests/public-long-failure.clyth',
               'tests/conformance/argument-text.clyth','tests/conformance/statement-text.clyth'):
    target = out/Path(source).stem
    run(cli,'emit-llvm',source,'-o',out/'app.ll')
    run(cc,'-O2','-g0','-Wno-override-module','-c',out/'app.ll','-o',out/'orig.o')
    intercept(out/'orig.o',out/'app.o')
    run(cc,'-O2','-g0','-s','-Wl,--gc-sections',out/'app.o',out/'platform.o',out/'standard.o',
        out/'audit.o',sdk/'lib/allocator.o','-o',target)
    run(sdk/'libexec/audit_no_gnu_abi.sh',target)
    def capture(extra, rc):
        result = subprocess.run([target], env=env|extra, capture_output=True, timeout=8)
        stderr=result.stderr.decode()
        if result.returncode!=rc or 'CLEANUP live=0 acquired=0 released=0' not in stderr:
            raise RuntimeError((source,extra,result.returncode,stderr))
        rows.append(dict(source=source,env=extra,exit=rc,stderr=stderr))
        return stderr
    base=capture({'CLYTH_AUDIT_REPORT_DESCRIPTORS':'1','CLYTH_AUDIT_REPORT_REALLOCS':'1'},0)
    for name,pattern in [('DESCRIPTOR','descriptor-attempts'),('REALLOC','growth-attempts')]:
        count=int(re.search(pattern+r' (\d+)',base)[1])
        for ordinal in range(1,count+1):
            capture({'CLYTH_AUDIT_FAIL_'+name+'_AT':str(ordinal)},1)
(out/'receipts.json').write_text(json.dumps(rows,indent=2)+'\n')
print(len(rows),'audited exits')
