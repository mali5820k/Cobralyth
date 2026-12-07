#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2022 Muhammad H. Ali (mali5820k)
# SPDX-License-Identifier: MIT
"""Qualify real native breakpoints and local values with GDB in a disposable directory."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import runpy
import shutil
import subprocess
import sys
import tempfile

HERE = Path(__file__).resolve().parent
SOURCE = HERE / 'example.clyth'


def check_private_symbols():
    canonical = runpy.run_path(str(HERE/'build.py'))['canonical']
    ir = '''@lit12 = private constant [6 x i8] c"@lit12"
@lit34 = private constant [6 x i8] c"second"
@init.site.4.12 = private alias ptr (), ptr @entry
define ptr @entry() {
  ret ptr @lit12
}
'''
    expected = canonical(ir)
    renamed = ir.replace('@lit12 =','@lit28 =').replace('ptr @lit12','ptr @lit28').replace('site.4.12','site.4.28')
    assert canonical(renamed)==expected
    for changed in (ir.replace('c"@lit12"','c"@lit28"'), ir.replace('ret ptr @lit12','ret ptr @lit34'),
                    ir.replace('@entry','@other'), ir.replace('private alias','internal alias')):
        assert canonical(changed)!=expected


def verify(directory):
    check_private_symbols()
    build = [sys.executable, '-B', str(HERE / 'build.py'), str(SOURCE)]
    exe = directory / 'debug application'
    tool = shutil.which('gdb') or shutil.which('gdb.minimal')
    if not tool:
        raise RuntimeError('GDB is required to verify source breakpoints')
    subprocess.run([*build, '--line', '4', '--watch', '4:count', '--line', '9',
                    '--watch', '9:count', '-o', exe], check=True)
    subprocess.run([exe], check=True)
    command = [tool, '-nx', '-q', '-batch', '-iex', 'set auto-load off',
               '-iex', 'set debuginfod enabled off', '-ex', 'set startup-with-shell off',
               '-ex', 'break example.clyth:9', '-ex', 'break example.clyth:4', '-ex', 'run']
    for _ in range(4):
        command += ['-ex', 'print/x count', '-ex', 'continue']
    result = subprocess.run([*command, '--args', exe], text=True, capture_output=True)
    transcript = result.stdout + result.stderr
    (directory / 'gdb.log').write_text(transcript)
    words = re.findall(r'^\$\d+ = (0x\w+)$', transcript, re.M)
    if result.returncode or words != ['0x28', '0x28', '0x29', '0x29'] or 'exited normally' not in transcript:
        raise RuntimeError('GDB did not observe the expected four local values. See ' + str(directory / 'gdb.log'))
    for arguments in [('--line', '1'), ('--line', '4', '--watch', '4:missing'),
                      ('--line', '4', '--watch', '9:count')]:
        target = directory / 'invalid'
        rejected = subprocess.run([*build, *arguments, '-o', target], capture_output=True)
        if rejected.returncode == 0 or any(directory.glob('invalid*')):
            raise RuntimeError('an invalid source observation was published')
    metadata = json.loads(Path(str(exe) + '.cdb.json').read_text())
    metadata.update(observedWords=words, debugger=Path(tool).name,
                    transcriptSha256=hashlib.sha256(transcript.encode()).hexdigest(),
                    rejectedInvalidLocations=3,verifiedPrivateSymbolComparison=True)
    return metadata


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--out', required=True, type=Path)
    out = parser.parse_args().out.resolve()
    out.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=out) as scratch:
        work = Path(scratch)
        try:
            evidence = verify(work)
        finally:
            if (work / 'gdb.log').exists():
                shutil.copyfile(work / 'gdb.log', out / 'gdb.log')
        (out / 'qualification.json').write_text(json.dumps(evidence, indent=2) + '\n')
