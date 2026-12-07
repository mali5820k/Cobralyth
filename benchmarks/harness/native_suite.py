# SPDX-FileCopyrightText: 2022 Muhammad H. Ali (mali5820k)
# SPDX-License-Identifier: MIT
"""Matched native suites through the public production CLI."""
import argparse,json,os,shutil,subprocess,sys,time
from pathlib import Path
from common import active, ROOT,digest

def save_json(path,value):
    pending=path.with_suffix(".pending");pending.write_text(json.dumps(value,indent=2)+"\n");pending.replace(path)

def main(argv):
    """Run the public compiler's offline workload matrix in a fresh output tree."""
    parser = argparse.ArgumentParser(description=main.__doc__)
    parser.add_argument('--compiler', type=Path, default=ROOT / 'dist/clythc')
    parser.add_argument('--output', type=Path, default=ROOT / '.build/benchmarks/native')
    parser.add_argument('--pairs', type=int, default=24)
    parser.add_argument('--resume',action='store_true')
    args = parser.parse_args(argv)
    if args.pairs < 6 or args.pairs % 6:
        parser.error('the managed-record controls require an even balance of all six orders')
    cli = args.compiler.resolve(strict=True)
    out = args.output.resolve()
    if out.exists() and not args.resume:
        parser.error('choose a fresh output directory')
    out.mkdir(parents=True,exist_ok=True)
    stamp=out/'native-inputs.json'
    settings=dict(pairs=args.pairs,compiler=str(cli),frontend=digest(cli.parents[1]/'libexec/frontend'),cpus=sorted(os.sched_getaffinity(0)))
    if stamp.exists() and json.loads(stamp.read_text())!=settings:raise ValueError('incompatible native resume')
    if not stamp.exists() and any(out.iterdir()):raise ValueError('refusing to reuse unrelated directory')
    save_json(stamp,settings)
    cache = out / '.build'
    for kind in ('zig-local', 'zig-global', 'tmp'):
        (cache / kind).mkdir(parents=True,exist_ok=True)
    env = dict(os.environ, TMPDIR=str(cache / 'tmp'), PYTHONDONTWRITEBYTECODE='1')
    groups = [
        ('collections', 'harness/matched/native_matrix.py', [cli], '--pairs'),
        ('lookup', 'harness/matched/lookup.py', [cli], '--pairs'),
        ('records', 'harness/matched/records.py', [cli], '--rounds'),
        ('large-records','harness/matched/records.py',[cli,'--large'],'--rounds'),
        ('kernels', 'harness/matched/kernels.py', ['--compiler', cli], '--pairs'),
    ]
    results=json.loads((out/'suite.json').read_text())['groups'] if (out/'suite.json').is_file() else {}
    cache_links = []
    try:
        for name, runner, compiler_args, option in groups:
            active('Clyth and native C: '+name)
            folder = out / name
            if results.get(name,{}).get('exit')==0:
                if digest(folder/'results.json')!=results[name]['receipt_sha256']:raise ValueError('modified completed group: '+name)
                continue
            if folder.exists():
                folder.rename(out/(name+'-interrupted-'+str(time.time_ns())))
            scratch = folder / '.build/clythc'
            scratch.mkdir(parents=True)
            for kind in ('zig-local', 'zig-global'):
                links = [scratch / kind]
                if name == 'collections':
                    links.append(folder / kind)
                for link in links:
                    link.symlink_to(cache / kind)
                    cache_links.append(link)
            cmd = [sys.executable, '-B', ROOT / 'benchmarks' / runner, *compiler_args, folder, option, str(args.pairs)]
            with (out / (name + '.log')).open('w') as log:
                trial = subprocess.run(cmd, env=env, stdout=log, stderr=subprocess.STDOUT)
            results[name] = {'exit': trial.returncode, 'argv': list(map(str, cmd))}
            if trial.returncode == 0:
                results[name]['receipt_sha256'] = digest(folder / 'results.json')
            save_json(out / 'suite.json', {'compiler': str(cli),
                      'frontend_sha256': digest(cli.parents[1] / 'libexec/frontend'), 'groups': results,'control_policy':'natural-native-v1'})
            if trial.returncode:
                print('Failed', name, '— see', out / (name + '.log'), file=sys.stderr)
                return trial.returncode
    finally:
        # No published binary, input, or receipt lives in the shared Zig caches.
        for link in cache_links:
            link.unlink(missing_ok=True)
        shutil.rmtree(cache)
    print('Saved', out / 'suite.json')
    return 0



if __name__=='__main__':raise SystemExit(main(sys.argv[1:]))
