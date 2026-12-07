# SPDX-FileCopyrightText: 2022 Muhammad H. Ali (mali5820k)
# SPDX-License-Identifier: MIT
"""Archive a completed, sealed fundamentals run. Does not select or publish an SDK."""
import argparse
from collections import defaultdict
import csv
import gzip
import hashlib
import json
from pathlib import Path
from statistics import median

ROOT = Path(__file__).resolve().parents[2]
EVIDENCE = ROOT / 'tests/release'
RESULTS = ROOT / 'benchmarks/results'
EXPERIMENTS = RESULTS / 'experimental-providers'


def read(path):
    return json.loads(path.read_bytes())


def sha(path):
    with path.open('rb') as f:
        return hashlib.file_digest(f, 'sha256').hexdigest()


def write(path, data):
    path.write_text(json.dumps(data, indent=2) + '\n')


def pack(src, dest):
    dest.write_bytes(gzip.compress(src.read_bytes(), mtime=0))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ('area', 'bootstrap', 'cold_result', 'out'):
        parser.add_argument(name, type=Path)
    args = parser.parse_args()
    area, out = args.area.resolve(), args.out.resolve()
    out.mkdir(parents=True, exist_ok=True)
    sealed = read(args.cold_result)
    sdk = ROOT / 'dist/releases' / sealed['release']
    previous = read(EVIDENCE / 'v1-native-algorithms.json')
    steps = read(args.bootstrap)
    stages = {row['stage']: row for row in steps if 'stage' in row}
    stage = stages['stage3']
    assert sealed['matches_current_package'] and sealed['enclosing_filesystem_sandbox']
    assert sealed['stage2'] == sealed['stage3'] == stage['binary'] == stages['stage2']['binary']
    assert sealed['stage3_llvm'] == stage['ir'] == stages['stage2']['ir']

    public = read(area / 'public/results.json')
    assert len(public['summary']) == 8 and public['blocks'] == 9
    assert public['inputs']['commands'][1][0] == str(sdk / 'bin/clythc')
    pack(area / 'public/results.json', out / 'public.json.gz')
    write(out / 'public-summary.json', public['summary'])
    sort = area / 'qualified-sort'
    inputs = read(sort / 'manifest.json')
    assert inputs['identities']['new']['frontend'] == stage['binary']
    assert inputs['raw_sha256'] == sha(sort / 'raw.jsonl')
    pack(sort / 'raw.jsonl', out / 'sort.jsonl.gz')
    write(out / 'sort-manifest.json', inputs)
    by_shape = defaultdict(list)
    for line in (sort / 'raw.jsonl').read_text().splitlines():
        row = json.loads(line)
        by_shape[row['seed'], row['kind'], row['n'], row['shape']].append(
            [median(row['samples'][key][inputs['warmup']:]) / row['n'] for key in ('old', 'new')])
    assert len(by_shape) == 2 * 3 * 2 * 8
    with (out / 'sort-summary.csv').open('w', newline='') as f:
        writer = csv.writer(f)
        writer.writerow(['seed', 'element', 'n', 'distribution', 'previous_ns_per_element',
                         'candidate_ns_per_element', 'median_paired_candidate_over_previous'])
        for keys, pairs in sorted(by_shape.items()):
            assert len(pairs) == inputs['blocks']
            previous_times, candidate_times = zip(*pairs)
            writer.writerow([*keys, median(previous_times), median(candidate_times),
                             median(new / old for old, new in pairs)])

    h2 = EXPERIMENTS / ('fundamentals-apps-' + sdk.name.split('-')[-1][:12] + '.json')
    apps = read(h2)
    assert apps['candidate'] == sdk.name
    lifecycle = read(area / 'lifecycles/audit.json')
    notices = read(area / 'notices/receipt.json')
    if notices['release'] != sdk.name or not notices['repeated_bytes_identical']:
        raise ValueError('missing deterministic application notices on the selected SDK')
    guarded = read(area / 'production-byte-check/qualification.json')
    assert guarded['release'] == sdk.name and guarded['guarded_cases'] == 15480
    assert guarded['application_ir_sha256'] == sha(area/'public/new.ll')
    write(out/'byte-qualification.json', guarded)
    targets = read(area/'production-byte-check/cross-codegen.json')
    assert targets['release'] == sdk.name and targets['ir_sha256'] == guarded['shim_ir_sha256']
    write(out/'cross-codegen.json', targets)
    result_files = [out/name for name in ('public.json.gz', 'public-summary.json',
                    'sort.jsonl.gz', 'sort-manifest.json', 'sort-summary.csv',
                    'byte-qualification.json', 'cross-codegen.json')]
    result_files.append(h2)
    for name in ('byte-kernels-confirm/manifest.json','float-parse-20261128/correctness.json',
                 'counted-search-20261128/views-and-correctness.json','table-qualification-integrated-20261128.json'):
        result_files.append(EXPERIMENTS/name)
    result_files.append(RESULTS/'experiments/sorting-2026-11-28/manifest.json')
    proof = dict(lifecycles=lifecycle, application_notices=notices,
                 results={str(path.relative_to(RESULTS)):sha(path) for path in result_files})
    stem = 'v1-fundamentals'
    bootstrap = EVIDENCE / (stem + '-bootstrap.json.gz')
    validation = EVIDENCE / (stem + '-validation.json.gz')
    cold = EVIDENCE / (stem + '-source-only.json')
    pack(args.bootstrap, bootstrap)
    validation.write_bytes(gzip.compress(json.dumps(proof,sort_keys=True).encode(),mtime=0))
    cold.write_bytes(args.cold_result.read_bytes())
    assets = {name:sha(sdk/name) for name in previous['assets']}
    assert assets['lib/allocator.o'] == previous['allocator_sha256']
    lib = ROOT / 'stdlib'
    prelude = b'\n'.join((lib/name).read_bytes() for name in (lib/'sources.txt').read_text().splitlines())
    report = dict(release=sdk.name, previous=previous['release'], source_only=cold.name,
                  bootstrap_receipt=bootstrap.name, bootstrap_sha256=sha(args.bootstrap),
                  validation_receipt=validation.name, validation_sha256=sha(validation),
                  frontend_sha256=stage['binary'], llvm_sha256=stage['ir'],
                  source_sha256=stage['source_sha256'], prelude_sha256=hashlib.sha256(prelude).hexdigest(),
                  allocator_sha256=assets['lib/allocator.o'], assets=assets, flags=stage['flags'],
                  native_target=stage['native_target'], lifecycle_audits=sum(map(len,lifecycle.values())),
                  native_executions_per_generation=sum(s.get('step','').startswith('stage3-run-') for s in steps),
                  rejections_per_generation=sum(s.get('step','').startswith('stage3-reject-') for s in steps),
                  evidence=str(out.relative_to(ROOT)), full_benchmark_run=False)
    write(EVIDENCE / (stem + '.json'), report)


if __name__ == '__main__':
    main()
