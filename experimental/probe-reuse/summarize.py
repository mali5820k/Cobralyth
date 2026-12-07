# SPDX-FileCopyrightText: 2022 Muhammad H. Ali (mali5820k)
# SPDX-License-Identifier: MIT
"""Regenerate paired summaries from immutable measurements; requires no compiler."""
import gzip
import json
import statistics
from pathlib import Path

ROOT=Path(__file__).resolve().parents[2]
RAW=ROOT/'benchmarks/results/experimental-providers'
DEST=ROOT/'benchmarks/results/experiments/probe-reuse-2026-11-28'
def summarize(path):
    data=json.loads(path.read_bytes()); series={}
    for row in data['samples']:
        if not row['block']:continue
        phases=row['phaseNsPerOp'] or {'process_ms':row['wallNs']/1e6}
        for op,value in phases.items():
            series.setdefault((row['case'],op,row['lane']),{})[row['block']]=value
    result=[]
    for (case,op,lane),samples in sorted(series.items()):
        base=series[case,op,'public']
        pairs=[v/base[k] for k,v in samples.items()]
        # Percentile bootstrap of paired blocks. Equal sample counts;
        # use the exact order-statistic bootstrap distribution of the median
        # for our odd block counts, with no Monte Carlo error.
        from math import comb
        n=len(pairs); ordered=sorted(pairs)
        def quantile(q):
            for j,v in enumerate(ordered,1):
                p=j/n
                if sum(comb(n,k)*p**k*(1-p)**(n-k) for k in range(n//2+1,n+1))>=q:return v
            return ordered[-1]
        result.append(dict(workload=case,operation=op,implementation=lane,n=n,
            unit='ms' if op=='process_ms' else 'ns/op',median=statistics.median(samples.values()),
            pairedRatio=statistics.median(pairs),paired95=[quantile(.025),quantile(.975)],
            fasterBlocks=sum(v<1 for v in pairs)))
    return result
if __name__=='__main__':
    result={p.stem:summarize(p) for p in sorted(RAW.glob('probe-*-20261128.json')) if 'samples' in json.loads(p.read_bytes())}
    (DEST/'paired.json.gz').write_bytes(gzip.compress((json.dumps(result,separators=(',',':'))+'\n').encode(),mtime=0))
