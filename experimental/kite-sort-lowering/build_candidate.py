# SPDX-FileCopyrightText: 2022 Muhammad H. Ali (mali5820k)
# SPDX-License-Identifier: MIT
"""Build the isolated Kite placement experiment against the selected public SDK."""
import argparse
from pathlib import Path
import shutil
import subprocess
import sys

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
SORT = ROOT / 'experimental/sorting'
sys.path.insert(0, str(SORT))
from notices import attach


def isolated_cli(area, release):
    sdk = area / 'sdk'
    (sdk / 'libexec').mkdir(parents=True)
    (sdk / 'bin').mkdir()
    for f in release.iterdir():
        if f.name not in ('bin', 'libexec'):
            (sdk / f.name).symlink_to(f)
    for f in (release / 'libexec').iterdir():
        target = area / 'frontend' if f.name == 'frontend' else f
        (sdk / 'libexec' / f.name).symlink_to(target)
    return Path(shutil.copy2(release / 'bin/clythc', sdk / 'bin/clythc'))


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('area', type=Path, help='new project-local output directory')
    p.add_argument('application', type=Path, help='frozen, concatenated sorting study source')
    args = p.parse_args()
    area, application = args.area.resolve(), args.application.resolve()
    if not area.is_relative_to(ROOT / '.build'):
        p.error('output directory must be inside this project’s .build tree')
    area.mkdir(parents=True)
    source = area / 'source'
    shutil.copytree(ROOT / 'compiler/selfhost', source)
    subprocess.run(['patch', '--batch', '--forward', '-p3', '-i', HERE / 'literal-loop-mode.patch'],
                   cwd=source, check=True)
    control = (ROOT / 'dist/clythc').resolve()
    subprocess.run([control, 'build', source, '-o', area / 'frontend'], cwd=ROOT, check=True)
    candidate = isolated_cli(area, control.parents[1])
    shutil.copy2(application, area / 'ports.clyth')
    for cli, name in ((control, 'control'), (candidate, 'ports')):
        subprocess.run([cli, 'build', area / 'ports.clyth', '--emit-llvm', area / (name + '.ll'),
                        '-o', area / name], cwd=ROOT, check=True)
        attach(area / name, False)
    subprocess.run([candidate, 'build', HERE / 'dispatch.clyth', '--emit-llvm',
                    area / 'dispatch.ll', '-o', area / 'dispatch'], cwd=ROOT, check=True)
    subprocess.run([area / 'dispatch'], check=True)
    calls = [line for line in (area / 'dispatch.ll').read_text().splitlines()
             if ' = call {i32,i1} @k.result.walk' in line and '%reply' not in line]
    if len(calls) != 4 or sum(line.endswith(' alwaysinline') for line in calls) != 3:
        raise ValueError('literal and dynamic-mode call-site gate diverged')


if __name__ == '__main__':
    main()
