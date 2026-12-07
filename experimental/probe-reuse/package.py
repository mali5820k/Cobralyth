# SPDX-FileCopyrightText: 2022 Muhammad H. Ali (mali5820k)
# SPDX-License-Identifier: MIT
"""Verify deployable code and generated notices against the measured executables."""
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path
from build import ROOT, WORK, BASE, HERE, run
from measure import digest, CORPUS

def check(sdk):
    out=WORK/'package';out.mkdir(exist_ok=True)
    receipt={};cli=sdk/'bin/clythc'
    def notices(exe):
        cs=json.loads(Path(str(exe)+'.licenses.json').read_bytes())['components']
        pkg=json.loads((sdk/'ExternalLicenses.json').read_bytes())['components']
        for component in ('cc','tables-boost-unordered'):
            assert next(c for c in pkg if c['id']==component)==next(c for c in cs if c['id']==component)
        return sorted(c['id'] for c in cs)
    for op,src,control in [
            ('scalar',ROOT/'experimental/table-study/workload.clyth','public-scalar'),
            ('records',ROOT/'benchmarks/clyth/matched/record-large.clyth','commit-records'),
            ('permuted',WORK/'permuted.clyth','commit-permuted'),
            ('app',CORPUS/'families.clyth','fusion-app')]:
        exe=out/op;ir=exe.with_suffix('.ll')
        run(cli,'build',src,'--emit-llvm',ir,'-o',exe)
        run(sdk/'libexec/audit_no_gnu_abi.sh',exe)
        named=WORK/('shipping-'+op)
        if not named.exists():named.symlink_to(exe)
        expected=WORK/control
        assert digest(exe)==digest(expected),(op,digest(exe),digest(expected))
        p=subprocess.run([exe],cwd=(CORPUS/'storage-projection-confirm-20261128/dense-16384' if op=='scalar' else CORPUS),capture_output=True,check=True)
        if op=='app':assert p.stdout==(CORPUS/'expected-index').read_bytes()
        receipt[op]=dict(elf=digest(exe),llvm=digest(ir),timedControl=control,identicalELF=True,abi=True,notices=notices(exe))
    for lane, compiler in [('base',BASE),('candidate',sdk)]:
        d=out/lane;d.mkdir(exist_ok=True);module=d/'h2wire.cmod';exe=d/'h2o'
        run(compiler/'bin/clythc','build-module',ROOT/'packages/native/h2o','--name','h2wire','-o',module)
        run(compiler/'bin/clythc','build',ROOT/'benchmarks/clyth/h2o/plaintext.clyth','--module','h2wire='+str(module),'-o',exe)
        run(compiler/'libexec/audit_no_gnu_abi.sh',exe)
        receipt['h2o-'+lane]=dict(elf=digest(exe),notices=notices(exe))
    assert receipt['h2o-base']==receipt['h2o-candidate']
    (out/'qualification.json').write_text(json.dumps(receipt,indent=2)+'\n')
    # Native failure audits and self-rebuilds install into a private copy.
    isolated=WORK/'shipping-sdk'
    for name in ('bin','lib','libexec'):shutil.copytree(sdk/name,isolated/name,dirs_exist_ok=True)
    for name in ('ExternalLicenses.json','THIRD_PARTY_PROVENANCE.md','licenses','zig'):
        if not (isolated/name).exists():(isolated/name).symlink_to(sdk/name)
    shutil.copytree(ROOT/'compiler/selfhost',isolated/'inputs/compiler',dirs_exist_ok=True)
    run(sys.executable,'-B',HERE/'gates.py','shipping')
if __name__=='__main__':check(Path(sys.argv[1]).resolve(strict=True))
