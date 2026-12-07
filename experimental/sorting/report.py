# SPDX-FileCopyrightText: 2022 Muhammad H. Ali (mali5820k)
# SPDX-License-Identifier: MIT
"""Publish deterministic, self-contained sorting experiment evidence from completed runs."""
import argparse
import csv
import gzip
import hashlib
import json
from pathlib import Path
import statistics
from measure import AREA, KINDS, ROOT, SHAPES

DEST = ROOT/'benchmarks/results/experiments/sorting-2026-11-28'

def put_compressed(path, source):
    path.write_bytes(gzip.compress(source.read_bytes(), compresslevel=9, mtime=0))

def number(x):
    return f'{x:.2f}'

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('runs',type=Path,nargs='+')
    parser.add_argument('--out',type=Path,default=DEST)
    args=parser.parse_args()
    args.out.mkdir(exist_ok=True,parents=True)
    rows=[]
    receipts={}
    for source in args.runs:
        meta=json.loads((source/'meta.json').read_text())
        raw=[json.loads(line) for line in (source/'raw.jsonl').read_text().splitlines()]
        medians={}
        for trial in raw:
            key=(trial['kind'],trial['n'],trial['shape'],trial['lane'])
            medians.setdefault(key,[]).append(statistics.median(trial['ns'][meta['warmups']:])/trial['n'])
        for (kind,n,shape,lane),samples in medians.items():
            if len(samples)!=meta['blocks']:raise ValueError((source.name,kind,n,shape,lane,len(samples)))
            rows.append((source.name,meta['seed'],kind,n,shape,lane,statistics.median(samples),min(samples),max(samples)))
        published=source.name+'.jsonl.gz'
        put_compressed(args.out/published,source/'raw.jsonl')
        receipts[source.name]=dict(meta=meta,raw=published,raw_sha256=hashlib.sha256((args.out/published).read_bytes()).hexdigest(),
                                  invocations=len(raw),timed_sorts=sum(len(t['ns'])-meta['warmups'] for t in raw))
    for filename in ['allocations.json','ownership/results.json','handles.json']:
        put_compressed(args.out/(filename.replace('/','-')+'.gz'),AREA/filename)
    (args.out/'manifest.json').write_text(json.dumps(dict(schemaVersion=1,scope='Diagnostic sorting comparison',unit='ns/element',
        statistic='Median of per-visit medians after one discarded warmup. Block extrema are observed ranges, not confidence intervals.',
        trials=receipts,allocation='Peak live requested bytes, timed kernel only; excludes stack, inputs and allocator retention.',
        ownership='ownership-results.json.gz',representation_control='handles.json.gz'),indent=2)+'\n')
    with (args.out/'summary.csv').open('w',newline='') as f:
        w=csv.writer(f);w.writerow(['run','seed','element','size','distribution','implementation','median_ns_per_element','minimum_block','maximum_block'])
        w.writerows(rows)
    out=['# Targeted sorting measurements','',
         'All values are ns/element. Lower is faster. Each table cell is the median across the two final seeded runs of the per-run median. Each run interleaved all implementations within each workload. The CSV retains both seeds, both sizes and their observed block ranges.','']
    final={path.name for path in args.runs[-2:]}
    if len({receipts[r]['meta']['seed'] for r in final})!=2:raise ValueError('two independent confirmation seeds required')
    for kind in KINDS:
        out+=['## '+kind+' at 16,384 elements','']
        data={}
        for run,_,k,n,shape,lane,v,_,_ in rows:
            if k==kind and n==16384 and run in final:data.setdefault((lane,shape),[]).append(v)
        out+=['| Implementation | '+' | '.join(SHAPES)+' |','|---|'+'---:|'*len(SHAPES)]
        for lane in dict.fromkeys(lane for lane,_ in data):
            out+=['| '+lane+' | '+' | '.join(number(statistics.median(data[lane,s])) for s in SHAPES)+' |']
        out+=['']
    out+=['[Methods, source and limitations](../../../../experimental/sorting/README.md) · [Raw sample manifest](manifest.json) · [Both sizes and seed-level ranges](summary.csv)']
    (args.out/'README.md').write_text('\n'.join(out)+'\n')

if __name__=='__main__':main()
