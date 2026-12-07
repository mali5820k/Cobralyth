# SPDX-FileCopyrightText: 2022 Muhammad H. Ali (mali5820k)
# SPDX-License-Identifier: MIT
"""Relink public CLI outputs with the compiler's allocation interceptor and run them."""
import argparse
import os
from pathlib import Path
import subprocess
from control_peer import exchange

parser=argparse.ArgumentParser()
parser.add_argument('cli',type=Path)
parser.add_argument('tests',type=Path,help='completed validate.sh output')
parser.add_argument('--loopback',action='store_true',help='also execute the socket backpressure test on localhost')
args=parser.parse_args()
root=Path(__file__).resolve().parents[3]
prefix=args.cli.resolve().parents[1]
area=args.tests.resolve()
out=area/'audit'
out.mkdir(exist_ok=True)
arch=os.uname().machine
env={**os.environ,'TMPDIR':str(out),'ZIG_LOCAL_CACHE_DIR':str(area/'.build/clythc/zig-local'),
     'ZIG_GLOBAL_CACHE_DIR':str(area/'.build/clythc/zig-global'),
     'CLYTH_ZIG_TARGET':arch+'-linux-musl','CLYTH_ZIG_STATIC':'1','CLYTH_PRODUCTION_LTO':'off',
     'CLYTH_ZIG':str(prefix/f'zig/{arch}-linux/zig-{arch}-linux-0.16.0/zig')}
env.pop('CLYTH_POLICY_COMMAND_LOG',None)
cc=prefix/'libexec/zig-c.sh'
def run(*argv,**kw):
    return subprocess.run(argv,cwd=out,env=env,check=True,**kw)
def wrap(source,name):
    target=out/(name+'-audit.o')
    # Interpose references to the allocator without replacing its implementation.
    ops=['malloc','calloc','realloc','free']
    run('objcopy',*(arg for sym in ops for arg in ('--redefine-sym',sym+'=__wrap_'+sym)),source,target)
    return target
platform=wrap(prefix/'lib/platform.o','platform')
standard=wrap(prefix/'lib/standard.o','standard')
diagnostics={'write-invalid':'byte 0: invalid write vector span','expired-payload':'byte 0: outside decoded frame payload'}
wire_cases = ['wire','dynamic','block','flatten','scheduler','timer','partial-frame','connection-wire',*diagnostics]
if args.loopback:
    wire_cases.extend(['socket-batch','control-peer'])
for name,modules in [(case,['h2wire']) for case in wire_cases] + [('stdlib',['paths','workers'])]:
    obj=out/(name+'.o')
    run(cc,'-O2','-g0','-ffunction-sections','-fdata-sections','-Wno-override-module','-c',area/(name+'.ll'),'-o',obj)
    objects=[wrap(obj,name)]
    for mod in modules:
        obj=out/(mod+'.o')
        with obj.open('wb') as f: run('ar','p',area/(mod+'.cmod'),'unit.o',stdout=f)
        objects.append(wrap(obj,mod))
    exe=out/name
    run(cc,'-O2','-g0','-Wl,--gc-sections',*objects,platform,standard,root/'tests/conformance/audit.c','-o',exe)
    log=out/(name+'.log')
    with log.open('wb') as f, (out/(name+'.stdout')).open('wb') as stdout:
        if name=='control-peer':
            status=exchange(exe,out,env,f)
        else:
            status=subprocess.run([exe],cwd=out,env=env,stdout=stdout,stderr=f,timeout=60).returncode
    lines=log.read_text().splitlines()
    if status != (1 if name in diagnostics else 0):
        raise RuntimeError(f'{name} exited {status}, see {log}')
    if name=='connection-wire' and (out/(name+'.stdout')).read_bytes()!=(area/'connection-wire.bin').read_bytes():
        raise RuntimeError('instrumented connection produced different wire bytes')
    if name in diagnostics and diagnostics[name] not in lines:
        raise RuntimeError(f'missing expected diagnostic in {log}')
    if 'CLEANUP live=0 acquired=0 released=0 attempts=0' not in lines:
        raise RuntimeError(f'missing shutdown audit for {name}')
    print(name, next(line for line in (out/(name+'.log')).read_text().splitlines() if line.startswith('CLEANUP ')))
