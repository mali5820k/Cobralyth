# SPDX-FileCopyrightText: 2022 Muhammad H. Ali (mali5820k)
# SPDX-License-Identifier: MIT
"""Audit qualified SDK compilation and link inputs, including the sealed bootstrap C inputs."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import shlex
import subprocess

ROOT=Path(__file__).resolve().parents[2]
def sha(path):
    with Path(path).open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def main():
    ap=argparse.ArgumentParser(description=__doc__);ap.add_argument('--out',required=True,type=Path);ap.add_argument('--compiler',type=Path,default=ROOT/'dist/clythc');a=ap.parse_args()
    out=a.out.resolve();out.mkdir(parents=True,exist_ok=True);cli=a.compiler.resolve(strict=True);sdk=cli.parents[1]
    source=ROOT/'benchmarks/clyth/collections.clyth'
    env=os.environ.copy();env['TMPDIR']=str(out)
    ir=out/'source.ll';app=out/'application';log=out/'link.trace'
    with log.open('w') as trace:
        subprocess.run(['bash','-x',cli,'build',source,'--emit-llvm',ir,'-o',app],env=env,cwd=out,stderr=trace,check=True)
    args=[shlex.split(line[2:]) for line in log.read_text().splitlines() if line.startswith('+ ') and '/libexec/zig-c.sh ' in line]
    if len(args)!=1:raise ValueError('expected a single public link')
    link=list(args[0]);inputs=[Path(x) for x in link if x.endswith(('.c','.o','.a','.ll','.so'))]
    if [p.name for p in inputs]!=['program.ll','platform.o','standard.o','allocator.o']:raise ValueError(inputs)
    receipt=json.loads((sdk/'bootstrap-receipt.json').read_text())
    standard=next(r for r in receipt if r.get('step')=='standard-library')
    ro=[Path(p) for i,p in enumerate(standard['argv']) if i and standard['argv'][i-1]=='--ro' and p.endswith(('.c','.h'))]
    if sorted(p.name for p in ro)!=['platform.h','production.c','rapidhash.h']:raise ValueError(ro)
    blocked=re.compile(r'(?:/third-party/(?:cc|experimental)(?:/|$)|\b(?:cc\.h|cstr_core\.c|cstr_misc\.c|m-dict\.h)\b)')
    if any(blocked.search(x) for r in receipt if 'argv' in r for x in r['argv']):raise ValueError('upstream container input in bootstrap')
    native=next(r for r in receipt if 'production_native' in r)
    if sha(sdk/'lib/standard.o')!=native['production_native']:raise ValueError('SDK native object differs from bootstrap')
    libsources=(ROOT/'stdlib/sources.txt').read_text().splitlines()
    needed={'collections/vector.clyth','collections/list.clyth','collections/map.clyth','collections/set.clyth','collections/buckets.clyth','strings.clyth'}
    if not needed<=set(libsources):raise ValueError('missing native collection implementation')
    link[link.index(str(inputs[0]))]=str(ir);link[-1]=str(out/'link-replay');link.insert(1,'-v')
    with (out/'driver.trace').open('w') as trace:subprocess.run(link,cwd=out,stderr=trace,stdout=trace,env=env|{'ZIG_GLOBAL_CACHE_DIR':str(out/'.build/clythc/zig-global'),'ZIG_LOCAL_CACHE_DIR':str(out/'.build/clythc/zig-local')},check=True)
    if sha(app)!=sha(out/'link-replay'):raise ValueError('link replay changed executable')
    if blocked.search((out/'driver.trace').read_text()):raise ValueError('third-party container reference in map')
    for op in [2,3,4,5,6]:
        (out/'case.input').write_text(f'{op} 1024 173 1\n')
        ns,n,answer=map(int,subprocess.check_output([app],cwd=out,text=True).split())
        if ns<=0 or n!=1024 or answer!={2:1024,3:1024,4:1024,5:1024,6:1536}[op]:raise ValueError((op,n,answer))
    notices=json.loads((out/'application.licenses.json').read_text())
    result=dict(release=sdk.name,frontend_sha256=sha(sdk/'libexec/frontend'),program=sha(app),llvm=sha(ir),source=str(source.relative_to(ROOT)),
        public_link=args[0],link_inputs=[p.name for p in inputs],driver_trace_sha256=sha(out/'driver.trace'),
        standard_object=sha(sdk/'lib/standard.o'),platform_object=sha(sdk/'lib/platform.o'),sealed_native_inputs=[p.name for p in ro],
        bootstrap_receipt_sha256=sha(sdk/'bootstrap-receipt.json'),native_sources={n:sha(ROOT/'stdlib'/n) for n in sorted(needed)},
        native_hash_dependency='Pinned rapidhash.h compiled into standard.o for native hash/FFI adapters.',
        notice_sha256=sha(out/'application.licenses.json'),notice_fields=list(notices),checked_cases=['Vector','List','Map','Set','string'])
    (out/'receipt.json').write_text(json.dumps(result,indent=2)+'\n');print(sdk.name,'native sources, sealed inputs, byte-identical link replay and five executions verified')
if __name__=='__main__':main()
