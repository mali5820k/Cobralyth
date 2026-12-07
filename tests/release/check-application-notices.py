# SPDX-FileCopyrightText: 2022 Muhammad H. Ali (mali5820k)
# SPDX-License-Identifier: MIT
"""Exercise deterministic application notices and companion propagation through the public CLI."""
import argparse
import hashlib
import json
import shutil
import subprocess
from pathlib import Path

ROOT=Path(__file__).resolve().parents[2]

def main():
    ap=argparse.ArgumentParser(description=__doc__);ap.add_argument('out',type=Path)
    ap.add_argument('--compiler',type=Path,default=ROOT/'dist/clythc')
    args=ap.parse_args(); out=args.out.resolve();out.mkdir(parents=True,exist_ok=False)
    cli=args.compiler.resolve(strict=True)
    def run(*argv,**kw):
        return subprocess.run(argv,cwd=out,check=True,capture_output=True,**kw)
    (out/'unit.clyth').write_text('int32 probeValue(){ return 43; }\n')
    (out/'app.clyth').write_text('import Probe\nint32 main(){ return probeValue()-43; }\n')
    run(cli,'build-module','unit.clyth','--name','Probe','-o','unit.cmod')
    base=json.loads((out/'unit.cmod.licenses.json').read_text())
    assert {r['id'] for r in base['components']}=={'clyth','cc','stc','rapidhash','mimalloc','zig','musl','stringzilla','tables-boost-unordered','tables-unordered-dense','tables-wyhash-lineage'}
    project=next(r for r in base['components'] if r['id']=='clyth')
    assert project['spdx']=='MIT' and project['licenseFiles'][0]['text']==(ROOT/'LICENSE').read_text()
    run(cli,'build-module',ROOT/'packages/native/h2o','--name','h2wire','-o','h2wire.cmod')
    h2_source=json.loads((ROOT/'packages/native/h2o/sources.txt.licenses.json').read_bytes())['components'][0]
    h2_module=json.loads((out/'h2wire.cmod.licenses.json').read_bytes())['components']
    assert h2_module.count(h2_source)==1 and 'h2o' not in {r['id'] for r in base['components']}
    run(cli,'build',ROOT/'benchmarks/clyth/h2o/plaintext.clyth','--module','h2wire=h2wire.cmod','-o','h2o')
    assert json.loads((out/'h2o.licenses.json').read_bytes())['components'].count(h2_source)==1
    # A distinct upstream notice from an independently supplied module.
    entry=dict(id='test-only-module',revision='fixture-1',licenseFiles=[dict(text='Fixture-only provenance marker')])
    bundle=dict(base,components=base['components']+[entry])
    (out/'unit.cmod.licenses.json').write_text(json.dumps(bundle))
    run(cli,'build','app.clyth','--module','Probe=unit.cmod','-o','app')
    run(out/'app')
    raw=(out/'app.licenses.json').read_bytes()
    assert json.loads(raw)['components'].count(entry)==1
    run(cli,'build','app.clyth','--module','Probe=unit.cmod','-o','app')
    assert raw==(out/'app.licenses.json').read_bytes()
    # An output LLVM name colliding with a supplied notice must fail before publication.
    before=(out/'unit.cmod.licenses.json').read_bytes()
    conflict=subprocess.run([cli,'build','app.clyth','--module','Probe=unit.cmod','-o','collision','--emit-llvm','unit.cmod.licenses.json'],cwd=out,capture_output=True)
    assert conflict.returncode and (out/'unit.cmod.licenses.json').read_bytes()==before and not (out/'collision').exists()
    (out/'receipt.json').write_text(json.dumps(dict(release=cli.parents[1].name,
        output_sha256=hashlib.sha256(raw).hexdigest(),components=[c['id'] for c in json.loads(raw)['components']],
        repeated_bytes_identical=True,collision_exit=conflict.returncode),indent=2)+'\n')
    shutil.rmtree(out/'.build')

if __name__=='__main__':main()
