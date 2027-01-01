#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 Muhammad H. Ali
# SPDX-License-Identifier: MIT
"""Build and identify the separate managed-sequence experiment from a verified source build."""
import argparse
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys

HERE = Path(__file__).resolve().parent
ARCH = HERE.parent
spec = importlib.util.spec_from_file_location('architecture_build', ARCH/'build.py')
architecture = importlib.util.module_from_spec(spec)
spec.loader.exec_module(architecture)


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--checkpoint', type=Path, required=True,
                        help='completed architecture run with selfhost/ and selfhost-generation-3/')
    parser.add_argument('--out', type=Path, required=True, help='new experiment directory')
    args = parser.parse_args()
    old = args.checkpoint.resolve(strict=True)
    host = old/'selfhost-generation-3'
    receipt = json.loads((host/'bootstrap-receipt.json').read_bytes())
    inputs = {name: sha(old/'selfhost'/name) for name in receipt['compilerSources']}
    if not receipt['converged'] or inputs!=receipt['compilerSources'] or sha(host/'libexec/frontend')!=receipt['frontendSha256']:
        parser.error('source and frontend do not match a converged Stage 3 receipt')
    out = args.out.resolve()
    out.mkdir(parents=True)
    source = out/'selfhost'
    shutil.copytree(old/'selfhost', source)
    overlay = ARCH/'managed-sequence.patch'
    subprocess.run(['patch','-p1','--fuzz=0','--batch','-i',overlay], cwd=source, check=True)
    sdk = out/'sdk'
    shutil.copytree(host, sdk, symlinks=True)
    env = os.environ | {'TMPDIR':str(out),'ZIG_GLOBAL_CACHE_DIR':str(architecture.AREA/'zig-global'),
                        'ZIG_LOCAL_CACHE_DIR':str(architecture.AREA/'zig-local'),'CLYTH_PRODUCTION_LTO':'off',
                        'CLYTH_ZIG_TARGET':os.uname().machine+'-linux-musl'}
    def run(*command):
        subprocess.run(command, cwd=out, env=env, check=True)
    ir = out/'frontend.ll'
    run(host/'bin/clythc','emit-llvm',source,'-o',ir)
    architecture.link_frontend(run,sdk/'libexec/zig-c.sh',sdk/'lib',ir,sdk/'libexec/frontend')
    # Give every generated binary a separate identity, even when a user invokes
    # it outside its build directory. The release SDK has no such overlay.
    identities = [(sdk/'libexec/clythc-core', 'Clyth v1.0.0 rev2 (release candidate)',
                   'Clyth rev2 managed-sequence experiment'),
                  (sdk/'libexec/target-library.py', '"v1.0.0-rev2"', '"rev2-managed-sequence-experiment"'),
                  (sdk/'libexec/diagnostics.py', "'release': 'v1.0.0-rev2'", "'release': 'rev2-managed-sequence-experiment'")]
    for path, previous, replacement in identities:
        text = path.read_text()
        if text.count(previous)!=1:
            raise ValueError('unexpected release identity in '+str(path))
        path.write_text(text.replace(previous,replacement))
    receipt.update(release='rev2-managed-sequence-experiment', status='experiment', converged=False,
                   sourceHost=receipt['frontendSha256'], frontendSha256=sha(sdk/'libexec/frontend'),
                   compilerSources={name:sha(source/name) for name in inputs},
                   stage1LlvmSha256=sha(ir), experimentalOverlaySha256=sha(overlay))
    receipt.pop('stages',None)
    architecture.write_json(sdk/'bootstrap-receipt.json',receipt)
    executable = architecture.successive_frontends(run,sdk,source,out)
    run(executable,'--version')
    run(sys.executable,'-B',HERE/'verify.py','--sdk',executable.parents[1],'--work',out/'qualification')
    print(executable.parents[1], flush=True)

if __name__=='__main__':
    main()
