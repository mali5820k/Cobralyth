#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 Muhammad H. Ali
# SPDX-License-Identifier: MIT
"""Compare grouped record-key placement with the qualified SDK and optional historical controls."""
import argparse
import gzip
import hashlib
import json
import os
from pathlib import Path
import random
import statistics
import subprocess

ROOT = Path(__file__).resolve().parents[2]
EVIDENCE = ROOT / 'tests/release'
MODES = ('dense-low', 'upper-32', 'identical', 'sixteen-per-hash', 'sparse-strided',
         'full-width-random', 'descending-near-maximum')


def sha(path):
    with path.open('rb') as source:
        return hashlib.file_digest(source, 'sha256').hexdigest()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--baseline', required=True, type=Path)
    parser.add_argument('--candidate', required=True, type=Path)
    parser.add_argument('--historical-sdks', type=Path, help='Optional directory of original SDK releases')
    parser.add_argument('--cpu', required=True, type=int)
    parser.add_argument('--out', required=True, type=Path)
    args = parser.parse_args()
    if args.cpu not in os.sched_getaffinity(0):
        parser.error('the timing CPU must be available')
    out = args.out.resolve()
    out.mkdir(parents=True, exist_ok=True)
    source = out/'archived-matrix.clyth'
    source.write_bytes(gzip.decompress((EVIDENCE/'v1-native-algorithms-previous-workload.clyth.gz').read_bytes()))
    if sha(source) != 'a0e93c0c084579ab6bf9322c860e3b1f4feb4f65fa46f26596b7eb3a50d94993':
        raise ValueError('archived workload differs from the historical receipts')
    compilers = {'baseline': args.baseline.resolve(), 'candidate': args.candidate.resolve()}
    if args.historical_sdks:
        for lane, receipt, key in [('measured-cc','v1-language-qualification','release'),
                                   ('last-cc','v1-grouped-tables','previous'),('first-grouped','v1-grouped-tables','release')]:
            tag = json.loads((EVIDENCE/(receipt+'.json')).read_bytes())[key]
            compilers[lane] = (args.historical_sdks/tag/'bin/clythc').resolve(strict=True)
    variants = {}
    for lane, cli in compilers.items():
        folder = out/lane
        folder.mkdir(exist_ok=True)
        rec = dict(release=cli.parents[1].name, frontend=sha(cli.parents[1]/'libexec/frontend'), programs={})
        variants[lane] = rec
        sources = {'matrix': source}
        if lane in ('baseline', 'candidate'):
            sources['distributions'] = EVIDENCE/'requirements/record-hash-distributions.clyth'
            for case in ['grouped-custom-hash','projected-hash','bucket-group-copy','record-keys','record-map','associative','vector-methods','json-model']:
                sources[case] = ROOT/'tests/conformance'/(case+'.clyth')
        for name, app in sources.items():
            binary = folder/name
            ir = folder/(name+'.ll')
            subprocess.run([cli,'build',app,'--emit-llvm',ir,'-o',binary], cwd=out, check=True)
            rec['programs'][name] = dict(source=sha(app), llvm=sha(ir), elf=sha(binary))
            if name not in ('matrix','distributions'):
                subprocess.run([binary], cwd=folder, check=True, stdout=subprocess.DEVNULL)
        print('built', lane, rec['release'], flush=True)

    rng = random.Random(173)
    samples = {}
    def save(name,lane,block,values):
        samples.setdefault(name,{}).setdefault(lane,[]).append(dict(block=block,ns_per_op=values))
    def launch(lane,program):
        path=out/lane
        return subprocess.check_output(['taskset','-c',str(args.cpu),path/program],cwd=path,text=True).splitlines()
    for block in range(8):
        for code,name in [(12,'archived-collision-insert'),(4,'builtin-map-replace'),(5,'builtin-set-miss')]:
            order=list(compilers) if code==12 else ['baseline','candidate']
            rng.shuffle(order)
            for lane in order:
                (out/lane/'case.input').write_text(f'{code} 16384 173 12\n')
                rows=[list(map(int,line.split())) for line in launch(lane,'matrix')]
                if len(rows)!=12 or any(ns<=0 or size!=answer or size!=16384 for ns,size,answer in rows):
                    raise ValueError('invalid archived workload output')
                save(name,lane,block,[ns/size for ns,size,_ in rows[4:]])
        order=['baseline','candidate'];rng.shuffle(order)
        for lane in order:
            visits=launch(lane,'distributions')
            if len(visits)!=35: raise ValueError('missing distribution rows')
            mode_rows={mode:[] for mode in MODES}
            for line in visits:
                mode,size,mt,st=map(int,line.split())
                if size!=(512 if mode==2 else 4096) or min(mt,st)<=0:raise ValueError('invalid distribution counts')
                mode_rows[MODES[mode]].append((mt/size,st/size))
            for mode,pairs in mode_rows.items():
                if len(pairs)!=5:raise ValueError('incomplete distribution')
                for i,container in enumerate(('map','set')):
                    save(container+'-'+mode,lane,block,[r[i] for r in pairs[1:]])
        print('completed block',block+1,flush=True)
    summary={k:{lane:statistics.median(statistics.median(b['ns_per_op']) for b in series)
                for lane,series in lanes.items()} for k,lanes in samples.items()}
    data=dict(cpu=args.cpu,blocks=8,seed=173,variants=variants,ns_per_operation=summary,samples=samples,
              methodology='Fresh process per block; first 4 of 12 archived iterations or first of 5 distribution iterations warm up. Median of block medians. No outlier removal.')
    (out/'qualification.json').write_text(json.dumps(data,indent=2)+'\n')
    print(json.dumps(summary,indent=2))


if __name__=='__main__':
    main()
