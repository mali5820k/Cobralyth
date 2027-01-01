#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 Muhammad H. Ali
# SPDX-License-Identifier: MIT
"""Qualify projected directory borrows and transactional stores on an isolated compiler."""
import argparse
import hashlib
import json
import os
import shutil
from pathlib import Path
import subprocess

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[3]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--sdk', type=Path, required=True)
    parser.add_argument('--work', type=Path, required=True)
    args = parser.parse_args()
    sdk = args.sdk.resolve(strict=True)
    work = args.work.resolve()
    work.mkdir(parents=True)
    compiler = sdk / 'bin/clythc'
    link = sdk / 'libexec/zig-c.sh'
    env = os.environ | {'TMPDIR': str(work), 'ZIG_GLOBAL_CACHE_DIR': str(ROOT / '.build/architecture/zig-global'),
                        'ZIG_LOCAL_CACHE_DIR': str(ROOT / '.build/architecture/zig-local')}
    results = {}

    def run(name, command, *, code=0, stdout=None, diagnostic=None, observations=(), extra=None):
        command = list(map(str, command))
        result = subprocess.run(command, cwd=work, env=env | (extra or {}), capture_output=True, text=True)
        output = result.stdout + result.stderr
        (work / (name + '.log')).write_text(json.dumps(command) + '\n' + output)
        if (result.returncode != code or stdout is not None and result.stdout != stdout or
                diagnostic and diagnostic not in output or any(expected not in output for expected in observations)):
            raise ValueError(f'{name}: expected exit {code}, observed {result.returncode}\n{output}')
        results[name] = {'exit': result.returncode}
        (work / 'checks.json').write_text(json.dumps(results, indent=2) + '\n')

    def module_flags(modules):
        return [arg for mod in modules for arg in ('--module', f'{mod}={work}/{mod}.cmod')]

    def build_module(name, source, requires=()):
        run('module-' + name, [compiler, 'build-module', source, '--name', name, '-o', name+'.cmod',
                               *module_flags(requires)])

    def program(name, text, modules, *, error=None, stdout=None):
        (work / (name+'.clyth')).write_text(text)
        command = [compiler, 'build', name+'.clyth', '-o', name, *module_flags(modules)]
        run('compile-'+name, command, code=1 if error else 0, diagnostic=error)
        if not error:
            run('run-'+name, [work / name], stdout=stdout)

    build_module('rows', HERE / 'rows.clyth')
    build_module('reader', HERE / 'read-row.clyth', ['rows'])
    build_module('sequence', HERE / 'sequence.clyth')
    build_module('resettable', HERE / 'resettable.clyth')
    machine = {}
    for spelling in ['implicit', 'short', 'full']:
        mode = 'share-by-default' if spelling == 'implicit' else 'copy-by-default'
        header = 'module-semantics: ' + mode + '\n'

        def borrow(kind, name, expression):
            if spelling == 'short':
                return f'{kind} {name}=view {expression};'
            if spelling == 'full':
                return f'view<{kind}> {name}={expression};'
            return f'{kind} {name}={expression};'

        source = header + 'import rows\nimport reader\nint32 main() {\n' + '\n'.join([
            'Rows owner=new Rows(); owner.addDefault(); owner.addDefault();', borrow('Rows', 'shared', 'owner'),
            borrow('Row', 'first', 'readRow(shared,0)'), 'first.id=5;', borrow('Vector<int32>', 'data', 'first.payload'),
            'data.push(13); Rows copy=owner.deepCopy();', borrow('Row', 'independent', 'copy[0]'),
            'independent.id=2;', borrow('Vector<int32>', 'other', 'independent.payload'), 'other[0]=28; copy=null;',
            'if(first.id!=5 || data[0]!=13 || dropTotal!=2) { return 1; }',
            'for (row in shared) { row.id=row.id+1; }', 'if (first.id!=6) { return 2; }',
            'int32 n=0; while (n<100) { owner.addDefault(); n=n+1; }',
            'if (first.id!=6 || shared.size()!=102) { return 3; }', 'owner=null;',
            'if (dropTotal!=9) { return 4; } emitText("ok\\n"); return 0; }\n'])
        live = 'cross-module-'+spelling
        program(live, source, ['rows','reader'], stdout='ok\n')
        machine[spelling] = hashlib.sha256((work / live).read_bytes()).hexdigest()
        program(live+'-stale', source.replace('if (dropTotal!=9)', 'if(first.id!=6 || dropTotal!=9)'),
                ['rows','reader'], error='CLY2101')
        reset = header + 'import resettable\nint32 main(){\n' + '\n'.join([
            'Resettable owner=new Resettable(); Resettable neighbour=new Resettable(); owner.add(); neighbour.add();',
            borrow('Resettable','alias','owner'), borrow('Sample','old','owner.at(0)'), 'old.id=17;',
            borrow('Vector<Sample>','descriptor','owner.storage()')]) + '\n'
        program('unrelated-reset-'+spelling, reset + 'neighbour.reset(); return old.id-17; }', ['resettable'])
        program('alias-reset-'+spelling, reset + 'alias.reset(); return old.id; }', ['resettable'], error='CLY2101')
        program('fresh-after-reset-'+spelling, reset + 'owner.reset(); if(descriptor.size()!=0){return 1;} owner.add();\n'
                + borrow('Sample','now','alias.at(0)') + 'now.id=11; return now.id-11; }', ['resettable'])
        adoption = header + 'import sequence\nstruct Cell {int32 id;}\nint32 main(){\n' + '\n'.join([
            'Sequence<Cell> cells=new Sequence<Cell>(); Cell item=new Cell(); item.id=31;',
            borrow('Cell','first','item'), 'cells.push(item);', borrow('Cell','second','cells.at(0)'), 'second.id=79;']) + '\n'
        program('commit-'+spelling, adoption + 'return first.id-79; }', ['sequence'])
        program('consumed-name-'+spelling, adoption + 'return item.id; }', ['sequence'], error='CLY2103')
        program('destroyed-origin-'+spelling, adoption + 'cells=null; return first.id; }', ['sequence'], error='CLY2101')
        program('cannot-adopt-view-'+spelling, adoption.replace('cells.push(item)', 'cells.push(first)') + 'return 0; }',
                ['sequence'], error='cannot consume a view')
        program('temporary-owner-'+spelling, header+'import sequence\nstruct Cell {int32 id;}\nint32 main(){'
                'Sequence<Cell> values=new Sequence<Cell>(); values.push(new Cell()); return values.size()-1; }', ['sequence'])
        program('iterator-replacement-'+spelling, header+'import rows\nint32 main(){ Rows data=new Rows();data.addDefault();'
                'for (row in data){data=null;}return 0;}', ['rows'], error='CLY')
        alias_push = (header+'import sequence\nstruct Cell {int32 id;}\nint32 main(){'
                      'Sequence<Cell> owner=new Sequence<Cell>();' +borrow('Sequence<Cell>','alias','owner')
                      +'Cell item=new Cell();item.id=73;'+borrow('Cell','before','item')
                      +'alias.push(item);'+borrow('Cell','after','owner.at(0)')+'before.id=44;')
        program('push-through-alias-'+spelling,alias_push+'return after.id-44;}', ['sequence'])
        program('push-and-clear-through-alias-'+spelling,alias_push+'alias.clear();return after.id;}', ['sequence'],error='CLY2101')
        nested = (header+'import sequence\nstruct Segment {Vector<int32> payload;}\n'
                  'struct Token {int32 id; Segment detail;}\nint32 main(){'
                  'Sequence<Token> stream=new Sequence<Token>();Token item=new Token();'
                  'item.id=51;item.detail=new Segment();'
                  +borrow('Segment','segment','item.detail')+borrow('Vector<int32>','bytes','segment.payload')
                  +'bytes.push(18);stream.push(item);'+borrow('Token','before','stream.at(0)')
                  +borrow('Vector<Token>','table','stream.values()')+'stream.clear();')
        program('structural-clear-'+spelling, nested+'if(table.size()!=0){return 3;}'
                'stream.push(new Token());return stream.size()-1;}', ['sequence'])
        program('structural-clear-releases-element-'+spelling,nested+'return before.id;}', ['sequence'],error='CLY2101')
        program('structural-clear-releases-child-'+spelling,nested+'return bytes[0];}', ['sequence'],error='CLY2101')
        bounds = (header+'import sequence\nstruct Sample {int32 value;}\nint32 main(){'
                  'Sequence<Sample> cells=new Sequence<Sample>();'
                  'try{'+borrow('Sample','missing','cells.at(0)')+'return 17;}'
                  'catch(Exception empty){if(empty.message!="directory index out of range"){return 18;}}'
                  'cells.push(new Sample());'
                  'try{'+borrow('Sample','negative','cells.at(-1)')+'return 19;}'
                  'catch(Exception wrong){if(wrong.message!="directory index out of range"){return 20;}}'
                  +borrow('Sample','valid','cells.at(0)')+'valid.value=31;return valid.value-31;}')
        program('checked-view-result-'+spelling,bounds,['sequence'])
    # Preserve the actual generic-token scanner from the published compiler.
    # Token indices become owned records. Only the table type and its
    # element-to-index projection change in the original scanner body.
    production = (ROOT/'compiler/selfhost/specialize.clyth').read_text()
    scanner = production[production.index('int32 closeAngle('):production.index('int32 findTemplates()')]
    scanner = scanner.replace('view<vector<int32>> tokens','view<Sequence<TokenId>> tokens')
    assert scanner.count('kinds[tokens[pos]]')==1
    scanner = scanner.replace('int32 k = kinds[tokens[pos]];',
                              'view<TokenId> token=tokens.at(pos); int32 k=kinds[token.id];')
    scanner_source = work/'scanner.clyth'
    scanner_source.write_text('import sequence\nstruct TokenId { int32 id; }\n'
                              'exception Syntax { Unterminated }\nVector<int32> kinds=new Vector<int32>();\n'
                              'void addKind(int32 k){kinds.push(k);}\n'
                              'int32 error(string msg){raise Syntax.Unterminated(msg);}\n'+scanner)
    build_module('scanner', scanner_source, ['sequence'])
    for label, prefix, view in [('implicit','share',''),('short','copy','view '),('full','copy','')]:
        kind = 'view<TokenId>' if label=='full' else 'TokenId'
        body = ('module-semantics: '+prefix+'-by-default\nimport scanner\nimport sequence\nint32 main(){'
                +'Sequence<TokenId> tokens=new Sequence<TokenId>();'
                +''.join('addKind('+str(kind)+');' for kind in [1,60,1,60,1,62,62])
                +'int32 i=0;while(i<7){TokenId item=new TokenId();item.id=i;tokens.push(item);i=i+1;}'
                +'if(closeAngle(tokens,2,7)!=6){return 11;}'
                +kind+' fourth='+view+'tokens.at(3);fourth.id=2;'
                +'if(closeAngle(tokens,2,7)!=5){return 12;}'
                +'view<TokenId> penultimate=tokens.at(5);view<TokenId> last=tokens.at(6);'
                +'penultimate.id=2;last.id=2;try{int32 pos=closeAngle(tokens,2,7);return 13;}'
                +'catch(Syntax.Unterminated err){if(err.message!="unterminated generic argument list"){return 14;}}'
                +'tokens.clear();')
        program('compiler-scanner-'+label, body+'return tokens.size();}', ['sequence','scanner'])
        program('compiler-scanner-stale-'+label,body+'return fourth.id;}', ['sequence','scanner'], error='CLY2101')
    program('reject-reentrant-destructor', 'import sequence\nint32 count=0;struct Token {'
            'void on_free(){count=count+1;}}\nint32 main(){Sequence<Token> stream=new Sequence<Token>();'
            'stream.push(new Token());stream.clear();return 0;}', ['sequence'], error='verified non-reentrant')
    if len(set(machine.values())) != 1:
        raise ValueError('equivalent borrow spellings produced different code: '+repr(machine))
    (work/'binary-identities.json').write_text(json.dumps(machine, indent=2)+'\n')
    common = (HERE / 'sequence.clyth').read_text()
    item = '\nstruct Item {int32 value;}\nint32 main(){Sequence<Item> rows=new Sequence<Item>(); rows.push(new Item()); return 0;}\n'
    program('reject-unverified-adoption', common.replace('this.entries.push(item);','this.entries.push(new T());')+item,
            [], error='adopts requires a single store')
    program('reject-captured-element', common+'\nstruct Ref {view<Row> value;}\nstruct Row {int32 id;}\n'
            'int32 main(){Sequence<Ref> rows=new Sequence<Ref>();return 0;}\n', [], error='without external borrows')
    wrong = ('struct Item {int32 id;}\nstruct Holder { Vector<Item> first; Vector<Item> second; '
             'view<Item> get(int32 i){backing_from this.first;return this.second[i];}}\nint32 main(){return 0;}\n')
    program('reject-wrong-field', wrong, [], error='violates backing_from')
    program('reject-local-forward', 'import rows\nimport reader\nview<Row> escape(){Rows local=new Rows();'
            'local.addDefault(); return readRow(local,0);}\nint32 main(){return 0;}\n', ['rows','reader'], error='CLY2103')
    program('reject-projection-forwarded-clear', 'import resettable\nvoid unproved(view<Resettable> data){data.reset();}\n'
            'int32 main(){return 0;}\n', ['resettable'], error='proven lexical receiver')
    program('reject-private-field', 'import rows\nint32 main(){Rows rows=new Rows();rows.entries=new Vector<Row>();return 0;}\n',
            ['rows'], error='private field is inaccessible')
    build = [compiler, 'build', HERE/'rollback.clyth', '-o', 'rollback', '--emit-llvm', 'rollback.ll', *module_flags(['sequence'])]
    run('compile-rollback', build)
    run('ordinary-rollback', [work/'rollback'], stdout='committed\n')
    run('compile-callers', [link,'-g0','-c','rollback.ll','-o','rollback.o'])
    for name, src in [('caller','rollback.o'), ('platform',sdk/'lib/platform.o')]:
        flags=[]
        for symbol in ('malloc','calloc','realloc','free'):
            prefix='__wrap_descriptor_' if name=='caller' and symbol in ('malloc','calloc') else '__wrap_'
            flags.extend(['--redefine-sym', symbol+'='+prefix+symbol])
        run('audit-'+name, ['objcopy',*flags,src,name+'.o'])
    shutil.copyfile(work/'sequence.cmod', work/'libsequence.a')
    run('link-audit', [link,'-g0','caller.o','platform.o','libsequence.a',sdk/'lib/standard.o',sdk/'lib/allocator.o',
                       ROOT/'tests/conformance/audit.c','-o','audit'])
    run('audit-commit', [work/'audit'], stdout='committed\n', observations=['CLEANUP live=0'])
    run('audit-rollback', [work/'audit'], code=38, observations=['CLEANUP live=0'], extra={'CLYTH_AUDIT_FAIL_REALLOC_AT':'1'})
    print(f'{len(results)} managed-sequence checks passed, including identical executables for three borrow spellings.')


if __name__ == '__main__':
    main()
