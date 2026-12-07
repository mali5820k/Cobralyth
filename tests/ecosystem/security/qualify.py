#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2022 Muhammad H. Ali (mali5820k)
# SPDX-License-Identifier: MIT
"""Verify opt-in erasure, rollback, physical stores and unaffected native applications."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]

def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()

def qualify(cli, control, out):
    out.mkdir(parents=True, exist_ok=True)
    sdk = cli.resolve().parents[1]
    env = dict(os.environ, ZIG_GLOBAL_CACHE_DIR=str(ROOT/'.build/clythc/zig-global'),
               ZIG_LOCAL_CACHE_DIR=str(ROOT/'.build/clythc/zig-local'))
    def run(*cmd, data=None, extra=None, status=0):
        p = subprocess.run(cmd, input=data, cwd=out, capture_output=True, env=env | (extra or {}))
        if p.returncode != status:
            raise RuntimeError(f'{cmd}: status {p.returncode}, {p.stderr.decode(errors="replace")}')
        return p.stdout + p.stderr

    ordinary = {}
    for case in ['value-view', 'vector-methods', 'json-model', 'native-sort-exception', 'record-map']:
        source = ROOT/'tests/conformance'/(case+'.clyth')
        for label, compiler in [('original',control),('new',cli)]:
            run(compiler,'build',source,'-o',f'{case}.{label}')
        original = sha(out/(case+'.original'))
        if original != sha(out/(case+'.new')):
            raise ValueError('different non-secret executable: '+case)
        ordinary[case]=original
    checks = {}
    for case in ['erase','entropy','worker']:
        run(cli,'build',HERE/(case+'.clyth'),'--emit-llvm',case+'.ll','-o',case)
        run(out/case)
        module=(out/(case+'.ll')).read_text()
        functions=re.compile(r'^define [^\n]+ \{\n.*?^\}',re.M|re.S)
        def instrument(m):
            function=m[0]
            header=function.splitlines()[0]
            if '@k.status.SecretBytes.constructor(' in header:
                assert function.count('call ptr @malloc(')==1
                return function.replace('call ptr @malloc(', 'call ptr @test_secret_alloc(')
            if '@k.status.SecretBytes.on_free(' in header:
                assert function.index('i1 true)') < function.index('call void @free(')
                return function.replace('call void @free(','call void @test_secret_release(')
            return function
        witnessed=functions.sub(instrument,module).replace('i32 @getentropy(', 'i32 @test_getentropy(')
        (out/'witness.ll').write_text(witnessed+'\ndeclare ptr @test_secret_alloc(i64)\ndeclare void @test_secret_release(ptr)\n')
        cc=sdk/'libexec/zig-c.sh'
        run(cc,'-O2','-Wno-override-module','-Wl,--gc-sections','witness.ll',HERE/'witness.c',
            sdk/'lib/platform.o',sdk/'lib/standard.o',sdk/'lib/allocator.o','-o','observed')
        expected = '1 1 3' if case=='entropy' else '2 2 0'
        assert ('witness '+expected).encode() in run(out/'observed')
        if case=='entropy':
            assert b'witness 1 1 2' in run(out/'observed',extra={'FAIL_SECOND_FILL':'1'},status=7)
        assert b'witness 0 0 0' in run(out/'observed',extra={'FAIL_SECRET_ALLOC':'1'},status=1)
        checks[case]=dict(originalElf=sha(out/case),observedAllocations=expected)
    # Inspect the retained operation after LLVM optimization. Include the complete
    # assembly as evidence; printf-style logs or timing alone would miss a dead wipe.
    bc=run('llvm-as','erase.ll','-o','-')
    optimized=run('opt','-passes=default<O2>','-S','-o','-','-',data=bc)
    assert re.search(rb'store volatile i[0-9]+ 0|@llvm.memset[^\n]*i1 true',optimized)
    (out/'erase.opt.ll').write_bytes(optimized)
    run(sdk/'libexec/zig-c.sh','-O2','-S','-Wno-override-module','erase.ll','-o','erase.s')
    assembly=(out/'erase.s').read_text()
    # This qualification targets the shipped x86-64 compiler. Follow its
    # inlined 129-byte wipe through the tail store to the actual release.
    if not re.search(r'movb\s+\$0, 128\(%\w+\)\n(?:\s*movq[^\n]*\n)?\s*callq?\s+free',assembly):
        raise AssertionError('missing final byte store before native release; inspect erase.s')
    reject=out/'invalid.clyth'
    for reason,source in [('copy','SecretBytes a=new SecretBytes(1); SecretBytes b=a; return b.size();'),
                          ('intrinsic','intrinsic_SpanErase(1,1); return 0;')]:
        reject.write_text('int32 main() { '+source+' }\n')
        failures=json.loads(run(cli,'check',reject,status=1))['diagnostics']
        assert any(entry['severity']==1 for entry in failures)
    result=dict(candidate=json.loads(run(cli,'--metadata'))['release'],baseline=json.loads(run(control,'--metadata'))['release'],
                unchangedExecutables=ordinary,secretCases=checks,optimizedIr=sha(out/'erase.opt.ll'),
                targetAssembly=sha(out/'erase.s'))
    (out/'qualification.json').write_text(json.dumps(result,indent=2)+'\n')
if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    for name in ['compiler','control','out']: p.add_argument('--'+name,type=Path,required=True)
    a=p.parse_args()
    qualify(a.compiler.resolve(),a.control.resolve(),a.out.resolve())
