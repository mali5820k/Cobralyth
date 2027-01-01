#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 Muhammad H. Ali
# SPDX-License-Identifier: MIT
"""From repository root run under unshare -Urn with an SDK prefix and a fresh work path."""
import argparse
import json
import os
from pathlib import Path
import shutil
import subprocess

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("prefix", type=Path)
parser.add_argument("work", type=Path)
args = parser.parse_args()
root = args.work.resolve()
root.mkdir(parents=True)
sdk = args.prefix.resolve()
cli = sdk/'bin/clyth'
compiler = sdk/'bin/clythc'
pm = sdk/'bin/clythp'
collection = sdk/'share/clyth/stdlib'
home = root/'home'
home.mkdir()
os.chdir(root)
os.environ.update(HOME=str(home), TMPDIR=str(root))
os.environ.pop('CLYTH_STDLIB', None)
(home/'.clythp.json').write_text('{"registries":["https://unreachable.invalid/store.json"]}\n')


def run(*cmd, fail=None, stdin=None):
    p = subprocess.run(cmd, text=True, capture_output=True, input=stdin)
    if fail is None:
        if p.returncode:
            raise RuntimeError(f"{cmd} failed\n{p.stdout}{p.stderr}")
    elif not p.returncode or fail not in p.stderr+p.stdout:
        raise RuntimeError(f"{cmd} expected {fail!r}, got {p.returncode}\n{p.stdout}{p.stderr}")
    return p.stdout


def package(name, code, deps):
    path = root/name
    path.mkdir()
    (path/'package.json').write_text(json.dumps(dict(name=name, version='1.0.0', compiler='1.1.0',
        license='MIT', credits=['Muhammad H. Ali'], dependencies=deps, resources=[])))
    shutil.copyfile(collection/'LICENSE', path/'LICENSE')
    (path/'sources.txt').write_text('logic.clyth\n')
    (path/'logic.clyth').write_text(code)
    run(cli, '--registry', root/'registry', 'publish', path)


def check(label):
    print('PASS', label, flush=True)


keys = [row['name'] for row in json.loads((collection/'modules.json').read_bytes())]
assert run(cli, 'version')==run(compiler,'--version')
assert run(cli, '--metadata')==run(compiler,'--metadata')
assert 'stdlib' not in run(pm,'--help')
assert 'External packages' in run(cli,'help')
run(cli,'stdlib',fail='unknown command')
run(pm, 'stdlib',fail='expected publish')
expected = {'clyth-' + name for name in (
    'cdb cli grpc gui http kafka kubernetes logging math parsers plot protobuf serial sql tls'
).split()} | {'c-openssl', 'c-crypto'}
assert len(keys) == len(expected) and set(keys) == expected, keys
run(cli, 'new', 'app')
os.chdir('app')
main = Path('main.clyth')
main.write_text('// import clyth-tls\nint32 main() {emitText("import clyth-http"); return 0;}\n')
run(cli, 'build')
assert run('./app')=='import clyth-http' and not Path('.clythp/stdlib').exists()
main.write_text('import clyth-logging\nint32 main() {stdout.println("Hello");return 0;}\n')
run(cli, 'build')
assert run('./app')=='Hello\n' and not Path('clyth.lock').exists()
assert not Path('.clythp').exists() and not Path('clyth.stdlib.lock').exists()
run(cli,'check')
run(compiler,'build',main,'-o','direct')
assert run('./direct')=='Hello\n'
run(cli, 'check', 'scratch.clyth', '--stdin', stdin=main.read_text())
check('standalone, project, editor buffer, comments and strings, one selected module')
package('local-number', 'int32 localNumber(){return 40;}\n', [])
package('local-answer', 'import local-number\nint32 localAnswer(){return localNumber()+2;}\n',['local-number@1.0.0'])
lock = Path('clyth.lock')
assert run(cli,'--registry',root/'registry','search','local-answer').strip()=='local-answer@1.0.0'
direct=root/'installed'
direct.mkdir()
os.chdir(direct)
run(cli,'--registry',root/'registry','install','local-answer')
main.write_text('import local-answer\nint32 main(){return localAnswer()-42;}\n')
run(cli,'build',main,'-o','project')
run('./project')
check('one-step external install and build')
os.chdir(root/'app')
def install(name):
    run(cli, '--registry', root/'registry', 'lock', name, '-o', lock)
    run(cli, '--registry', root/'registry', '--offline', 'sync', lock)

install('local-answer')
previous = lock.read_bytes()
link = Path('.clythp/current').readlink()
main.write_text('''import local-answer
import clyth-logging
import clyth-parsers
int32 main(){
    TomlDocument app=new TomlDocument("name = 'Orbit'");
    stdout.println(app.value("name"));
    emitNumber(localAnswer());
    return 0;
}
''')
(root/'registry').rename(root/'unavailable')
run(cli, 'build', '.', '-o', 'mixed')
assert run('./mixed')=='Orbit\n42'
notices = Path('mixed.licenses.json').read_text()
for name in ['clyth-logging','clyth-parsers','local-answer','local-number']:
    assert name+'@' in notices, name
assert lock.read_bytes()==previous and Path('.clythp/current').readlink()==link
run(pm, '--offline','verify',lock)
check('offline third-party graph, notices, unchanged external lock and unchanged current')
copy = root/'fresh'
copy.mkdir()
for src in [main,lock,Path('project.json')]:
    shutil.copy2(src,copy)
os.chdir(copy)
run(pm,'--registry',root/'unavailable','--offline','sync',lock)
run(cli,'build','.', '-o','mixed')
assert run('./mixed')=='Orbit\n42'
check('clean offline restoration')
os.chdir(root/'app')
(root/'unavailable').rename(root/'registry')
package('clyth-logging', 'int32 shadow(){return 1;}\n', [])
install('clyth-logging')
run(cli, 'check', '.',fail='project dependency conflicts with standard library module')
check('colliding project package fails before linking')
os.chdir(root)
for name in keys:
    assert (collection/'modules'/name/'sources.txt.licenses.json').is_file()
    assert (collection/'compiled'/(name+'.cmod')).is_file()
src = root/'route.clyth'
src.write_text('import clyth-http\nint32 main(){return 0;}\n')
run(cli, 'build',src,'-o','route')
assert run('./route')==''
check('HTTP imports TLS automatically in dependency order')


assert 'c-openssl@' in Path('route.licenses.json').read_text()
for name in keys:
    src.write_text('import '+name+'\nint32 main(){return 0;}\n')
    run(cli,'check',src)
check('all bundled modules independently importable')
