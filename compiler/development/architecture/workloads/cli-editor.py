#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 Muhammad H. Ali
# SPDX-License-Identifier: MIT
"""Run after stdlib-imports.py with the same SDK prefix and work directory."""
from pathlib import Path
import json
import os
import subprocess
import sys

prefix, work = (Path(p).resolve() for p in sys.argv[1:])
cli = prefix/'bin/clyth'
project = work/'fresh'
source = project/'main.clyth'
uri = source.as_uri()
env = dict(os.environ, HOME=str(work/'home'), TMPDIR=str(work))
env.pop('CLYTH_LSP_COMPILER', None)
proc = subprocess.Popen([cli, 'lsp'], stdin=subprocess.PIPE, stdout=subprocess.PIPE, cwd=work,
                        env=env)
seq = 0


def send(method, params, notify=False):
    global seq
    seq += 1
    msg = dict(jsonrpc='2.0', method=method, params=params)
    if not notify:
        msg['id'] = seq
    data = json.dumps(msg).encode()
    proc.stdin.write(b'Content-Length: %d\r\n\r\n' % len(data) + data)
    proc.stdin.flush()


def receive():
    while True:
        size = None
        while True:
            line = proc.stdout.readline()
            assert line, 'language server exited'
            if not line.strip():
                break
            if line.lower().startswith(b'content-length:'):
                size = int(line.split(b':')[1])
        data = json.loads(proc.stdout.read(size))
        if data.get('method') == 'window/logMessage':
            raise AssertionError(data)
        if data.get('method') == 'textDocument/publishDiagnostics':
            return data['params']['diagnostics']
        if data.get('id') == seq:
            return data['result']


def open_buffer(text):
    send('textDocument/didOpen', dict(textDocument=dict(uri=uri, languageId='clyth', version=seq, text=text)), True)
    return receive()


def complete(text, prefix):
    cut = text[:text.index(prefix)+len(prefix)]
    pos = dict(line=cut.count('\n'), character=len(cut.split('\n')[-1]))
    send('textDocument/completion', dict(textDocument=dict(uri=uri), position=pos))
    return {r['label']: r for r in receive()['items']}


try:
    send('initialize', dict(rootUri=project.as_uri(), capabilities={}))
    assert receive()['serverInfo']['version']=='1.1.0'
    send('initialized', {}, True)
    original = source.read_text()
    for mode in ('share-by-default','copy-by-default'):
        text = ('' if mode.startswith('share') else 'module-semantics: '+mode+'\n') + original
        ds = open_buffer(text)
        assert not ds, ds
        modules = complete(text, 'import c')
        assert set(complete(text, 'import clyth-')) == {m for m in modules if m.startswith('clyth-')}
        bundled = json.loads((prefix/'share/clyth/stdlib/modules.json').read_bytes())
        assert set(modules) == {item['name'] for item in bundled}, sorted(modules)
        assert modules['clyth-parsers']['textEdit']['range']['start']['character']==7
        assert 'local-answer' in complete(text,'import local-')
        items = complete(text, 'int32 main')
        assert all(k in items for k in ('TomlDocument','localAnswer','stdout','readTextFile')), items.keys()
        assert 'FileLogger' in items and 'HttpRequest' not in items
        assert mode in items['view']['detail'], items['view']
        assert 'println' in complete(text, 'stdout.')
        assert 'value' in complete(text, 'app.')
        assert 'intrinsic_struct' not in items and 'push' not in items
        send('textDocument/didClose',dict(textDocument=dict(uri=uri)),True)
        receive()
        sample = '''import clyth-http
struct Row { private int32 secret; int32 value; }
int32 check(view<Map<int32,int32>> counts) {
    Set<int32> seen=new Set<int32>();
    List<int32> ids=new List<int32>();
    Vector<Row> data=new Vector<Row>();
    HttpRequest request=new HttpRequest();
    // Completion in unfinished code must not use declarations in comments.
    counts.put(1,2); seen.add(1); ids.append(1);
    data.reserve(1); data[0].value; request.headerValues;
    return 0;
}
int32 main() { return 0; }
'''
        open_buffer(text[:text.find('import ')] + sample)
        for name,expected in [('counts.',{'put','contains_key','remove','snapshotKeys'}),('seen.',{'add','contains','values'}),('ids.',{'append','get','prepend'}),('data.',{'push','reserve','resize'}),('data[0].',{'value'}),('request.',{'headerValues','headerNames'})]:
            found=complete(text[:text.find('import ')] + sample,name)
            assert expected<=set(found) and not {'token','secret','head','buckets','main','intrinsic_struct'} & set(found), (name, found.keys())
        print('PASS installed collection, indexed object and HTTP completion', mode)
        print('PASS imports, package API, receiver completion and diagnostics', mode)
        send('textDocument/didClose',dict(textDocument=dict(uri=uri)),True)
        receive()
    bad = 'int32 main(){return noSuchValue;}\n'
    assert any('CLY' in str(item) for item in open_buffer(bad))
    print('PASS compiler diagnostics from unsaved source')
    send('shutdown', None)
    receive()
    send('exit', None, True)
    assert proc.wait(timeout=5)==0
finally:
    if proc.poll() is None:
        proc.kill()
        proc.wait()
