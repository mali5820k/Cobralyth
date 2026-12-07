#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2022 Muhammad H. Ali (mali5820k)
# SPDX-License-Identifier: MIT
"""Install an SDK twice, detach its source distribution, compile offline, then uninstall."""
import argparse
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parents[2]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('out', type=Path)
    parser.add_argument('--compiler', type=Path, default=ROOT/'dist/clythc')
    args = parser.parse_args()
    out = args.out.resolve()
    out.mkdir(exist_ok=True, parents=True)
    sdk = args.compiler.resolve(strict=True).parents[1]
    with tempfile.TemporaryDirectory(dir=out) as tmp:
        work = Path(tmp)
        repo = work/'checkout'
        (repo/'compiler').mkdir(parents=True)
        (repo/'dist/releases').mkdir(parents=True)
        for name in ('install.sh','uninstall.sh'):
            shutil.copy2(ROOT/name, repo/name)
        subprocess.run(['cp','-a','--reflink=auto',sdk,repo/'dist/releases'/sdk.name],check=True)
        (repo/'dist/toolchains').symlink_to(sdk.parents[1]/'toolchains')
        (repo/'dist/clythc').symlink_to(Path('releases')/sdk.name/'bin/clythc')
        (repo/'compiler/production-release.txt').write_text(sdk.name+'\n')
        prefix = work/'relocated prefix'
        env = dict(os.environ, PREFIX=str(prefix))
        for _ in range(2):
            subprocess.run([repo/'install.sh'], env=env, check=True)
        shutil.rmtree(repo/'dist')
        shutil.copy2(ROOT/'tests/conformance/value-view.clyth', work/'program.clyth')
        cli = prefix/'bin/clythc'
        seal = ['python3','-I','-B',ROOT/'compiler/build/seal.py']
        for path in ('/usr','/bin','/lib','/lib64','/etc','/dev/urandom','/sys/devices/system/cpu'):
            if Path(path).exists():
                seal += ['--ro',path]
        seal += ['--rw','/dev/null','--rw',work,'--']
        process = subprocess.run(seal+[cli,'build','program.clyth','-o','app'], cwd=work, capture_output=True)
        assert process.returncode == 0 and not process.stdout and not process.stderr, process.stderr
        subprocess.run(seal+[work/'app'], cwd=work, check=True)
        assert (work/'app.licenses.json').is_file()
        subprocess.run([repo/'uninstall.sh'],env=env,check=True)
        assert not cli.is_symlink() and not (prefix/'lib/clyth/releases'/sdk.name).exists()
    (out/'receipt.json').write_text(json.dumps(dict(release=sdk.name, repeatInstall=True,
        detachedDistribution=True, isolatedCompile=True, quietBuild=True, nativeExit=0, removed=True),indent=2)+'\n')


if __name__ == '__main__':
    main()
