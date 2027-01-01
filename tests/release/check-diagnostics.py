#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2022 Muhammad H. Ali (mali5820k)
# SPDX-License-Identifier: MIT
"""Exercise the shipped driver, including presentation, editor buffers and CI policy."""
import argparse
import json
from pathlib import Path
import subprocess


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('out', type=Path)
    parser.add_argument('--compiler', type=Path, required=True)
    args = parser.parse_args()
    out = args.out.resolve()
    out.mkdir(parents=True, exist_ok=True)
    cli = args.compiler.resolve(strict=True)
    results = {}

    def run(argv, status, source=None):
        p = subprocess.run([cli, *argv], cwd=out, text=True, input=source, capture_output=True)
        assert p.returncode == status, (argv, p.returncode, p.stdout, p.stderr)
        return p.stdout, p.stderr

    def check(name, source, status, codes, flags=()):
        argv = ['check', 'main.clyth', '--stdin', *flags]
        raw, _ = run(argv, status, source)
        records = json.loads(raw)['diagnostics']
        assert [d['code'] for d in records] == codes, (name, records)
        text, _ = run([*argv, '--diagnostic-format', 'text'], status, source)
        assert '\x1b' not in text
        if status:
            assert text.splitlines()[-1].startswith('Compilation failed:')
        else:
            if not records:
                assert text == ''
        (out / (name + '.txt')).write_text(text)
        results[name] = records
        return records, text

    sample = 'int32 main() {\n\tint32 count = 10;\n\treturn coutn;\n}\n'
    ds, text = check('transposition', sample, 1, ['CLY1102'])
    error = ds[-1]
    assert "Unknown variable 'coutn'" in text and "Did you mean 'count'?" in text
    assert error['range']['start'] == {'line': 2, 'character': 8}
    assert error['data']['suggestions'][0]['expectedText'] == 'coutn'
    assert text.splitlines() == [
        "error[CLY1102]: Unknown variable 'coutn'.",
        '  → main.clyth:3:9',
        '    2 │     int32 count = 10;',
        '    3 │     return coutn;',
        '      │            ^^^^^',
        "  note: 'count' is in scope here.",
        '    → main.clyth:2:8',
        '      2 │     int32 count = 10;',
        '        │           ^^^^^',
        "  suggestion: Did you mean 'count'?",
        '      │     return count;',
        '',
        'Compilation failed: 1 error.',
    ]
    check('corrected', sample.replace('coutn', 'count'), 0, [])
    ambiguous = 'int32 main() { int32 cart=0; int32 cot=2; return cat; }'
    ds, _ = check('ambiguous', ambiguous, 1,
                  ['CLY1102'])
    assert not ds[-1].get('data', {}).get('suggestions')
    ds, text = check('types', 'int32 main() { return true; }', 1, ['CLY1101'])
    assert 'Expected int32' in text and 'bool' in text
    ds, text = check('independent', 'int32 main() { ] ] return 0; }', 1, ['CLY1003','CLY1003'])
    assert ds[0]['range'] != ds[1]['range']
    blocks = text.rstrip().split('\n\n')
    assert len(blocks) == 3 and blocks[-1] == 'Compilation failed: 2 errors.'
    for block in blocks[:2]:
        head, *details = block.splitlines()
        assert head.startswith('error[CLY1003]') and all(line.startswith('  ') for line in details)
    check('unreachable', 'int32 main() { return 0; return 1; }', 1, ['CLY1501'])
    check('missing-module', 'import tools\nint32 main() { return 0; }', 1, ['CLY1201'])
    warning = 'int32 main() { int32 count=10; return 0; }'
    check('unused', warning, 0, ['CLY3102'])
    check('ci', warning, 1, ['CLY3102'], ['--warnings-as-errors'])
    check('disabled', warning, 0, [], ['--warnings-as-errors','--disable-warning','CLY3102'])
    (out/'main.clyth').write_text(warning)
    run(['build','main.clyth','--warnings-as-errors','-o','unexpected'], 1)
    assert not (out/'unexpected').exists() and not (out/'unexpected.licenses.json').exists()
    (out/'support.clyth').write_text('int32 tally() { return 1; }')
    run(['build-module','support.clyth','--name','support','-o','support.cmod'], 0)
    ds, _ = check('missing-import','int32 main() { return tally(); }', 1,['CLY1102'],['--module','support=support.cmod'])
    assert 'import support' in ds[-1]['data']['hints'][0]
    assert ds[-1]['relatedInformation'][0]['location']['uri'].startswith('clyth-module:')
    check('imported','import support\nint32 main() { return tally(); }',0,[],['--module','support=support.cmod'])
    corpus = {}
    fixtures = Path(__file__).resolve().parents[1] / 'conformance'
    sdk = cli.parents[1]
    receipt = json.loads((sdk / 'bootstrap-receipt.json').read_bytes())
    if isinstance(receipt, dict) and receipt.get('converged') is True:
        # Rev2 records its self-host convergence separately. The host receipt
        # names the original V1 source cases we must still run on this compiler.
        receipt = json.loads((sdk / 'bootstrap-host-v1.json').read_bytes())
    if not isinstance(receipt, list):
        raise ValueError('expected a public conformance command list')
    for step in receipt:
        label = step.get('step', '')
        positive = label.startswith('public-conformance-')
        if not positive and not label.startswith('public-rejection-'):
            continue
        name = label.removeprefix('public-conformance-').removeprefix('public-rejection-')
        source = fixtures / (name + '.clyth')
        if not source.exists():
            source = fixtures.parent / 'release/requirements' / source.name
        raw, _ = run(['check', source], 0 if positive else 1)
        items = json.loads(raw)['diagnostics']
        assert all('range' in d and d['range']['start']['line'] >= 0 and d['uri'] == source.as_uri() for d in items), (label, items)
        if not positive:
            assert any(d['severity'] == 1 and d['code'] != 'CLY1000' for d in items), (name, items)
        corpus[name] = [d['code'] for d in items]
    assert corpus, 'the SDK did not identify any public conformance cases'
    (out / 'corpus.json').write_text(json.dumps(corpus, indent=2)+'\n')
    results['frontend'] = json.loads(run(['--metadata'],0)[0])['frontendSha256']
    (out/'results.json').write_text(json.dumps(results, indent=2)+'\n')
    print(f'{len(results)-1} targeted scenarios and {len(corpus)} conformance inputs passed')


if __name__ == '__main__':
    main()
