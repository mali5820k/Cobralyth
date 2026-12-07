# SPDX-FileCopyrightText: 2022 Muhammad H. Ali (mali5820k)
# SPDX-License-Identifier: MIT
"""Rebuild public IR and audit actual allocation sites through failure and teardown."""
import argparse
import json
import os
from pathlib import Path
import subprocess

ROOT = Path(__file__).resolve().parents[2]
parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument('compiler', type=Path)
parser.add_argument('output', type=Path)
parser.add_argument('--language-gates',action='store_true',help='audit typed handlers and foreach in the candidate SDK')
args = parser.parse_args()
cli, out = args.compiler.resolve(), args.output.resolve()
sdk = cli.parents[1]
out.mkdir(exist_ok=True, parents=True)
for name in ('tmp', 'zig-global', 'zig-local'):
    (out/name).mkdir(exist_ok=True)
env = dict(os.environ, TMPDIR=str(out/'tmp'), ZIG_GLOBAL_CACHE_DIR=str(out/'zig-global'),
           ZIG_LOCAL_CACHE_DIR=str(out/'zig-local'), CLYTH_ZIG_TARGET='x86_64-linux-musl',
           CLYTH_ZIG=str(next((sdk/'zig/x86_64-linux').glob('*/zig'))), CLYTH_ZIG_STATIC='1')
cc = sdk/'libexec/zig-c.sh'

def run(*cmd):
    return subprocess.run(cmd, cwd=out, env=env, check=True, capture_output=True).stdout

def intercept(src, dest, symbols):
    # The descriptor wrappers count every fresh malloc/calloc call, including
    # zero-filled routine launch frames and LLVM-folded native descriptors.
    mapping = {s: '__wrap_' + ('descriptor_' if s in ('malloc','calloc') else '') + s for s in symbols}
    run('objcopy', *[arg for name, target in mapping.items()
                     for arg in ('--redefine-sym', f'{name}={target}')], src, dest)

family = ['malloc','calloc','realloc','free']
for stem in ('platform','standard'):
    intercept(sdk/f'lib/{stem}.o',out/f'{stem}.o',family+(['pthread_create'] if stem=='standard' else []))
run(cc,'-O2','-g0','-c', ROOT/'tests/conformance/audit.c','-o',out/'audit.o')
run(cc,'-O2','-g0','-c', ROOT/'tests/release/thread-start-fault.c','-o',out/'fault.o')
builtin_json='json' in json.loads(run(cli,'--metadata')).get('builtInModules',[])
if not builtin_json:
    run(cli,'build-module',ROOT/'packages/native/json/json.clyth','--name','json','-o',out/'json.cmod')
    (out/'module-original.o').write_bytes(run('ar','p',out/'json.cmod','unit.o'))
    intercept(out/'module-original.o',out/'module.o',family)
(out/'input.json').write_bytes(b'{"nul":"a\\u0000b","nested":[1,-2.5e-4,{"k":true}],"large":"' + b'x'*256 + b'"}')
results={}
language_cases=('exception-alloc','exception-join-return','exception-scope','exception-worker','json-iteration') if args.language_gates else ()
requirements={'exception-scope','exception-worker','json-iteration'}
for name in (*language_cases,*(['json-model'] if builtin_json else []),'routine-loan-scope','routine-loan-scope-failure','routine-arguments-view','routine-void','routine-directory','routine-directory-repeat','routine-arguments','routine-arguments-failure','routine-owned','routine-owned-discard','routine-scope-failure','json'):
    is_json=name=='json'
    src=ROOT/('benchmarks/clyth/json/native.clyth' if is_json else ('tests/release/requirements/' if name in requirements else 'tests/conformance/')+name+'.clyth')
    module=['--module','json='+str(out/'json.cmod')] if is_json and not builtin_json else []
    run(cli,'emit-llvm',src,*module,'-o',out/'app.ll')
    run(cc,'-O2','-g0','-Wno-override-module','-ffunction-sections','-c',out/'app.ll','-o',out/'original.o')
    intercept(out/'original.o',out/'app.o',family)
    exe=out/name
    run(cc,'-Wl,--gc-sections',out/'app.o',*([out/'module.o'] if is_json and not builtin_json else []),
        out/'platform.o',out/'standard.o',out/'audit.o',out/'fault.o',sdk/'lib/allocator.o','-o',exe)
    for mode in (('parse','write','check') if is_json else ('run',)):
        argv=[exe,mode,'2',out/'input.json'] if is_json else [exe]
        rows=[]
        def observe(extra, expected):
            p=subprocess.run(argv,cwd=out,env=env|extra,capture_output=True,timeout=15)
            stderr=p.stderr.decode()
            rows.append(dict(injection=extra,exit=p.returncode,stderr=stderr,stdout=p.stdout.decode(errors='replace') if name=='exception-alloc' else None))
            if name=='exception-alloc' and expected==0 and extra.get('CLYTH_AUDIT_FAIL_DESCRIPTOR_AT', extra.get('CLYTH_AUDIT_FAIL_REALLOC_AT')) and p.stdout!=b'caught':
                raise RuntimeError(('injected failure bypassed handler',rows[-1]))
            if p.returncode!=expected or 'CLEANUP live=0 acquired=0 released=0' not in stderr:
                (out/'first-failure.json').write_text(json.dumps(rows[-1],indent=2))
                raise RuntimeError((name,mode,rows[-1]))
            return stderr
        raw=observe({'CLYTH_AUDIT_REPORT_REALLOCS':'1','CLYTH_AUDIT_REPORT_DESCRIPTORS':'1'},int(name in ('routine-loan-scope-failure','routine-scope-failure','routine-arguments-failure','routine-directory-repeat')))
        growth=int(raw.split('growth-attempts ')[1].split()[0])
        for n in range(1,growth+1):
            observe({'CLYTH_AUDIT_FAIL_REALLOC_AT':str(n)},int(name!='exception-alloc' or n==1))
        descriptors=int(raw.split('descriptor-attempts ')[1].split()[0])
        for n in range(1,descriptors+1):
            observe({'CLYTH_AUDIT_FAIL_DESCRIPTOR_AT':str(n)},int(name!='exception-alloc'))
        if name=='exception-alloc':
            if not descriptors: raise RuntimeError('deferred descriptor path was not exercised')
            observe({'CLYTH_AUDIT_FAIL_DESCRIPTOR_FROM':'1'},0)
            if rows[-1]['stdout']!='caught': raise RuntimeError('persistent OOM did not enter handler')
        if name.startswith('routine-') or name in ('exception-worker','exception-join-return'):
            observe({'CLYTH_FAIL_THREAD_START':'1'},1)
        results[name+'/'+mode]=rows
(out/'audit.json').write_text(json.dumps(results,indent=2)+'\n')
print(len(results),'paths,',sum(map(len,results.values())),'audited executions')
