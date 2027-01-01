#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 Muhammad H. Ali
# SPDX-License-Identifier: MIT
"""Exercise independent alias choices with a value oracle and LLVM verification."""
import argparse
import hashlib
import itertools
import json
from pathlib import Path
import subprocess

MODES = [('implicit', 'share', '', 'T'), ('short', 'copy', 'view ', 'T'),
         ('full', 'copy', '', 'view<T>')]
SOURCE = """module-semantics: MODE-by-default
struct T { int32 x; }
T make(int32 x){ T t=new T(); t.x=x;return t.transfer(); }
int32 test(bool left) {
    T a=make(1);T b=make(2);T c=make(3);
    BIND first=VIEWa; BIND second=VIEWa;
    if(left){ YES } else { NO }
    CONTINUE
}
int32 main(){if (test(true)!=LEFT || test(false)!=RIGHT){return 97;}return 0;}
"""
TAILS = {
    'unchanged': '',
    'replace-a': 'a=make(7);',
    'replace-b': 'b=make(9);',
    'unrelated': 'c=make(9);',
    'rebound': 'c=make(13);first=c;',
}


def verify(compiler, work, results, case, source, invalid):
    texts = set()
    for name, mode, prefix, decl in MODES:
        stem = case + '-' + name
        exe = work / stem
        path = exe.with_suffix('.clyth')
        path.write_text(source.replace('MODE', mode).replace('BIND', decl).replace('VIEW', prefix))
        ir = exe.with_suffix('.ll')
        result = subprocess.run([compiler, 'build', path, '--emit-llvm', ir, '-o', exe],
                                text=True, capture_output=True)
        if invalid:
            if not result.returncode or 'CLY2101' not in result.stderr:
                raise ValueError((stem, 'expected expired borrow', result.stderr))
            results[stem] = {'diagnostic': result.stderr}
            continue
        if result.returncode:
            raise ValueError((stem, result.stderr))
        subprocess.run(['opt', '-passes=verify', '-disable-output', ir], check=True)
        subprocess.run([exe], check=True)
        data = subprocess.check_output(['objcopy', '-O', 'binary', '--only-section=.text', exe, '/dev/stdout'])
        digest = hashlib.sha256(data).hexdigest()
        results[stem] = {'nativeText': digest}
        texts.add(digest)
    if len(texts) > 1:
        raise ValueError(('native code', case))


def qualify(compiler, work):
    work.mkdir(exist_ok=True, parents=True)
    results = {}
    for reverse, swap, tail in itertools.product([False, True], [False, True], TAILS):
        arms, values = [], []
        for arm, (x, y) in enumerate([('a', 'b'), ('b', 'a')]):
            statements = [f'{x}=make({11+arm});', f'first={x};']
            statements.insert(0 if reverse else 2, f'second={y};')
            arms.append(''.join(statements))
            # The first name sees the new object, the second sees the untouched one.
            vx = 13 if tail == 'rebound' else 11 + arm
            values.append(10 * vx + (2 - arm))
        if swap:
            arms.reverse()
            values.reverse()
        source = (SOURCE.replace('YES', arms[0]).replace('NO', arms[1])
                  .replace('LEFT', str(values[0])).replace('RIGHT', str(values[1]))
                  .replace('CONTINUE', TAILS[tail] + 'return 10*first.x+second.x;'))
        verify(compiler, work, results, f'order-{int(reverse)}-{int(swap)}-{tail}', source,
               tail in ('replace-a', 'replace-b'))
    (work / 'results.json').write_text(json.dumps(results, indent=2) + '\n')
    print(len(results), 'expected decisions with opposite owners and orderings')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('compiler', type=Path)
    parser.add_argument('work', type=Path)
    args = parser.parse_args()
    qualify(args.compiler.absolute(), args.work.resolve())
