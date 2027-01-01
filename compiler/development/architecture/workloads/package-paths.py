#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 Muhammad H. Ali
# SPDX-License-Identifier: MIT
"""Check package identifiers and package-relative paths independently of the install prefix."""
from pathlib import Path
import argparse
import hashlib
import io
from zipfile import ZipFile
import json
import subprocess

def check(prefix, work):
    work.mkdir(parents=True)
    pm, cc = prefix/'bin/clythp', prefix/'bin/clythc'
    store = work/'registry'
    failures = []
    def test(label, command, valid, diagnostic=''):
        result = subprocess.run(command, cwd=work, capture_output=True, text=True)
        text = result.stderr + result.stdout
        (work/(label+'.log')).write_text(text)
        if (result.returncode == 0) != valid or (diagnostic and diagnostic not in text):
            failures.append(label)
        print(label, result.returncode, text.splitlines()[0][:135] if text else '')
    def package(label, name, source='src/main.clyth', resources=(), valid=False):
        root = work/label
        root.mkdir()
        (root/'package.json').write_text(json.dumps(dict(name=name,version='1.0.0',compiler='1.0.0',
            license='MIT',credits=['Muhammad H. Ali'],dependencies=[],resources=list(resources))))
        (root/'LICENSE').write_text('MIT\n')
        (root/'sources.txt').write_text(source+'\n')
        (root/source).parent.mkdir(exist_ok=True)
        (root/source).write_text('int32 answer() { return 42; }\n')
        for item in resources:
            (root/item).write_text('test\n')
        diagnostic = 'package paths cannot contain whitespace' if not valid and label!='name' else ''
        test(label,[pm,'--registry',store,'publish',root],valid,diagnostic)
        test(label+'-module',[cc,'build-module',root,'--name',name,'-o',work/(label+'.cmod')],valid,diagnostic)
    package('clean','valid-name',valid=True)
    package('name','my package')
    package('space','bad-path','src/my file.clyth')
    package('tab','bad-tab','src/my\tfile.clyth')
    package('resource','bad-resource',resources=['two words.txt'])
    package('unicode','bad-unicode','src/new\u00a0file.clyth')
    package('directory','bad-dir','two\u2003words/main.clyth')
    package('ideographic','bad-wide','src/my\u3000file.clyth')
    # Recreate a previous-format package with a matching archive hash and CRC.
    # Verify the reader rejects the actual member, before activation.
    legacy = work/'previous'
    objects = legacy/'objects'
    objects.mkdir(parents=True)
    header, row = (store/'index').read_text().splitlines()
    key, source, notices, deps = row.split('\t')
    stream=io.BytesIO()
    with ZipFile(store/'objects'/source) as prior, ZipFile(stream,'w') as output:
        for info in prior.infolist():
            data = prior.read(info)
            info.filename = info.filename.replace('main.clyth','my file.clyth')
            if info.filename=='sources.txt':
                data=data.replace(b'main.clyth',b'my file.clyth')
            output.writestr(info,data)
    payload = stream.getvalue()
    changed = hashlib.blake2b(payload,digest_size=32).hexdigest()
    (objects/changed).write_bytes(payload)
    (objects/notices).write_bytes((store/'objects'/notices).read_bytes())
    (legacy/'index').write_text(header+'\n'+'\t'.join([key,changed,notices,deps])+'\n')
    test('install',[pm,'--registry',legacy,'install','valid-name'],False,'package paths cannot contain whitespace')
    if (work/'.clythp/current').is_symlink() or (work/'.clythp/current').exists():
        failures.append('unexpected package activation')
    for form,spelling in [('bare','my package'),('quoted','"my package"')]:
        src = work/(form+'.clyth')
        src.write_text('import '+spelling+'\nint32 main(){ return 0; }\n')
        test(form,[cc,'build',src,'-o',work/form],False)
    if failures:
        raise SystemExit('Unexpected outcomes: '+', '.join(failures))
    print('Package names, source and resource paths and import spelling passed.')

if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('prefix',type=Path)
    parser.add_argument('work',type=Path)
    args=parser.parse_args()
    check(args.prefix.resolve(),args.work.resolve())
