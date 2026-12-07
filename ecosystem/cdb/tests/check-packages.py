#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2022 Muhammad H. Ali (mali5820k)
# SPDX-License-Identifier: MIT
"""Install independent CDB source closures and qualify a real offline client."""
import argparse
import hashlib
import json
from pathlib import Path
import runpy
import struct
import subprocess
import sys

CDB = Path(__file__).resolve().parents[1]
INCUBATOR = CDB.parents[1]/'packages/incubator'
PACKAGES = [CDB, CDB/'cli', INCUBATOR/'gui', CDB/'gui', INCUBATOR/'sha256', CDB/'examples/fingerprint']


def identity(path):
    manifest = json.loads((path/'package.json').read_text())
    return manifest['name']+'@'+manifest['version']


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def validate(cli, compiler, out, gdb):
    out.mkdir(parents=True)
    registry = out/'registry'
    def run(*cmd, data=None):
        return subprocess.run(cmd, cwd=out, input=data, capture_output=True, check=True, timeout=180).stdout
    def pkg(*args):
        return run(cli, '--registry', registry, *args)
    for package in PACKAGES:
        pkg('publish', package)
    apps = [CDB/'cli', CDB/'gui', CDB/'examples/fingerprint']
    for app in apps:
        key = identity(app)
        pkg('lock', key, '-o', key+'.lock')
        pkg('sync', key+'.lock', '--dest', key)
    registry.rename(out/'release-registry')
    results = {}
    for app in apps:
        key = identity(app)
        pkg('sync', key+'.lock', '--dest', key)
        sources = out/key/'current'
        packaged = sources/key
        manifest = json.loads((packaged/'package.json').read_text())
        expected = {key}
        program = {'cdb_cli':'cdb', 'cdb_gui':'cdb-gui', 'cdb_fingerprint':'fingerprint'}[manifest['name']]
        for origin, folder in [('direct',app), ('offline',packaged)]:
            work = out/origin
            work.mkdir(exist_ok=True)
            bindings = []
            for dependency in manifest['dependencies']:
                expected.add(dependency)
                module = dependency.split('@')[0]
                library = sources/dependency if origin=='offline' else next(p for p in PACKAGES if identity(p)==dependency)
                archive = work/(module+'.cmod')
                run(compiler, 'build-module', library, '--name', module, '-o', archive)
                bindings.extend(['--module', f'{module}={archive}'])
            run(compiler, 'build', folder, *bindings, '-o', work/program)
        generated = [program, *(dep.split('@')[0]+'.cmod' for dep in manifest['dependencies'])]
        for name in generated:
            assert (out/'direct'/name).read_bytes() == (out/'offline'/name).read_bytes(), name
            notices = name+'.licenses.json'
            a = json.loads((out/'direct'/notices).read_bytes())['components']
            b = json.loads((out/'offline'/notices).read_bytes())['components']
            records = {component['id']: component for component in b}
            assert len(records)==len(b), notices
            for component in a:
                assert records[component['id']] == component
            if name==program:
                for component in expected:
                    license_file = records[component]['licenseFiles'][0]
                    license_bytes = (sources/component/'LICENSE').read_bytes()
                    assert license_file['text'].encode()==license_bytes
                    assert license_file['sha256']==hashlib.sha256(license_bytes).hexdigest()
            results[name] = sha(out/'offline'/name)
            results[notices] = sha(out/'offline'/notices)
    installed = out/identity(CDB/'examples/fingerprint')/'current'
    tools = installed/identity(CDB)
    binary = out/'offline/fingerprint'
    reader = out/'offline/cdb'
    original = out/'original.cdbt'
    replay = out/'replay.cdbt'
    branch = out/'branch.cdbt'
    source = out/'input.bin'
    body = b'2026 ledger extract\x00\xff\n' * 9
    replacement = 'corrected ledger entry'
    source.write_bytes(body)
    want = hashlib.sha256(body).hexdigest()
    assert run(binary, original, source).strip().decode()==want
    source.unlink()
    assert run(binary, replay, '', original).strip().decode()==want
    assert original.read_bytes()==replay.read_bytes()
    run('bash', tools/'branch.sh', reader, binary, original, '3', replacement, branch)
    run(reader, 'verify-tape', original, '3', replacement, branch)
    alternate = hashlib.sha256(replacement.encode()).hexdigest()
    assert alternate.encode() in run(reader, 'get', branch, '9', '1', 'sha256')
    assert b'backing destroyed at step 10' in run(reader, 'get', branch, '10', '1', 'borrowed')
    trace_lines = run(reader, 'lifetime', branch, '10', '1').decode().splitlines()
    assert [int(line.split()[1]) for line in trace_lines]==[1,2,8,10]
    scenes = runpy.run_path(str(CDB/'tests/check.py'))['frames']
    actions=runpy.run_path(str(CDB/'tests/check.py'))['actions']
    frames=scenes(run(out/'offline/cdb-gui',branch,'main.clyth','61','--source',CDB/'examples/fingerprint/main.clyth',
                      data=actions(3,20,500002,23,2000,0)))
    assert 'Step 9 of 11' in frames[1] and any('borrowed' in label for label in frames[2])
    assert 'Live' in frames[3] and any('Object 1' in label for label in frames[3])
    assert any('own    context' in label for label in frames[4])
    assert 'Step 1 of 11' in frames[5]
    receipt = dict(locks={identity(p):sha(out/(identity(p)+'.lock')) for p in apps},
                   artifacts=results, inputSha256=want, branchInputSha256=alternate,
                   exactReplay=sha(replay), branchTrace=sha(branch), lifetimeSteps=[1,2,8,10],
                   graphicalSteps=[9,2,1])
    if gdb:
        native = out/'fingerprint-debug'
        native_trace = out/'fingerprint-native.cdbt'
        src = installed/identity(CDB/'examples/fingerprint')/'main.clyth'
        for name in ('build.py', 'record.py'):
            assert (tools/'dwarf'/name).read_bytes()==(CDB/'dwarf'/name).read_bytes()
        run(sys.executable, '-B', tools/'dwarf/build.py', src, '--compiler', compiler,
            '--module', 'cdb='+str(out/'offline/cdb.cmod'), '--module', 'sha256='+str(out/'offline/sha256.cmod'),
            '--line','19','--watch','19:length','--line','59','-o',native)
        run(sys.executable, '-B', tools/'dwarf/record.py', '--cdb', reader, '-o', native_trace,
            native, out/'native-semantic.cdbt', '', original)
        assert original.read_bytes()==(out/'native-semantic.cdbt').read_bytes()
        native_events = run(reader, 'timeline', native_trace)
        assert f'length = {len(body):#x}'.encode() in native_events
        assert b'enter  thread 1  frame 2  f.fingerprint' in native_events
        assert b'enter  thread 1  frame 1  k.result.runFingerprint' in native_events
        receipt['nativeRecording'] = sha(native_trace)
        receipt['watchedByteCount'] = len(body)
    (out/'qualification.json').write_text(json.dumps(receipt,indent=2)+'\n')


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--cli', type=Path, required=True)
    parser.add_argument('--compiler', type=Path, required=True)
    parser.add_argument('--out', type=Path, required=True, help='new directory for sources, programs and evidence')
    parser.add_argument('--gdb', action='store_true', help='also trace the packaged offline client using GDB')
    args = parser.parse_args()
    try:
        validate(args.cli.resolve(strict=True), args.compiler.resolve(strict=True), args.out.resolve(), args.gdb)
    except subprocess.CalledProcessError as exc:
        sys.stderr.buffer.write(exc.stdout or b'')
        sys.stderr.buffer.write(exc.stderr or b'')
        raise
