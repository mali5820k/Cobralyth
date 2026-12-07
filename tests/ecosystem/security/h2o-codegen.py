#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2022 Muhammad H. Ali (mali5820k)
# SPDX-License-Identifier: MIT
"""Compare optimized H2O application code from two SDKs without starting a server."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess

ROOT = Path(__file__).resolve().parents[3]

def compare(compiler, baseline, out):
    data = {}
    env = os.environ | {'ZIG_GLOBAL_CACHE_DIR': str(ROOT/'.build/clythc/zig-global'),
                        'ZIG_LOCAL_CACHE_DIR': str(ROOT/'.build/clythc/zig-local')}
    for label, cli in [('before', baseline), ('after', compiler)]:
        target = out/label
        target.mkdir(parents=True, exist_ok=True)
        def run(*command):
            return subprocess.run(command, check=True, cwd=target, env=env, capture_output=True).stdout
        # Modules carry the SDK identity. Rebuild the same sources through each driver.
        run(cli, 'build-module', ROOT/'packages/native/h2o', '--name', 'h2wire', '-o', 'h2wire.cmod')
        run(cli, 'build', ROOT/'benchmarks/clyth/h2o/plaintext.clyth', '--module', 'h2wire=h2wire.cmod',
            '--emit-llvm', 'app.ll', '-o', 'h2o')
        run(cli.parents[1]/'libexec/zig-c.sh', '-O2', '-Wno-override-module', '-c', 'app.ll', '-o', 'application.o')
        assembly = run('llvm-objdump', '-dr', '--no-show-raw-insn', 'application.o')
        (target/'assembly.txt').write_bytes(assembly)
        data[label] = {name: hashlib.sha256((target/name).read_bytes()).hexdigest()
                       for name in ['assembly.txt', 'application.o', 'h2o']}
    data['sameApplicationObject'] = data['before']['application.o'] == data['after']['application.o']
    data['sameInstructionsAndRelocations'] = data['before']['assembly.txt'] == data['after']['assembly.txt']
    (out/'results.json').write_text(json.dumps(data, indent=2)+'\n')
    if not data['sameApplicationObject'] or not data['sameInstructionsAndRelocations']:
        raise AssertionError('H2O application code changed; inspect both objects before requalification')

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    for name in ['compiler', 'control', 'out']:
        p.add_argument('--'+name, type=Path, required=True)
    a=p.parse_args()
    compare(a.compiler.resolve(), a.control.resolve(), a.out.resolve())
