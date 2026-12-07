# SPDX-FileCopyrightText: 2022 Muhammad H. Ali (mali5820k)
# SPDX-License-Identifier: MIT
"""Recreate the selection tables from immutable, paired raw samples."""
from collections import defaultdict
import json
from pathlib import Path
from statistics import median, quantiles
ROOT=Path(__file__).resolve().parents[2]
RAW=ROOT/'benchmarks/results/experimental-providers'
OUT=ROOT/'benchmarks/results/experiments/storage-preservation-2026-11-28'
def stats(values):
    q=quantiles(values,n=4,method='inclusive')
    return dict(median=median(values),q1=q[0],q3=q[2],blocks=len(values))
def summarize(series,phase):
    base=RAW/f'{series}-{phase}-20261128'
    scalar=json.loads(base.with_suffix('.json').read_bytes());apps=json.loads(Path(str(base)+'-application.json').read_bytes())
    rows=defaultdict(lambda:defaultdict(dict))
    for r in scalar['records']:
        if not r['block']:continue
        for op,t in r['ns'].items():
            rows[r['case']+'/'+op][r['lane'].removeprefix('clyth-').replace('boost-flat','boost')][r['block']]=t/scalar['inputs'][r['case']]['count']
    for r in apps['records']:
        if not r['block']:continue
        for op,t in (r['nsPerOp'] or {'through_exit_ms':r['wallNs']/1e6}).items():rows[r['workload']+'/'+op][r['lane']][r['block']]=t
    result={}
    for op,lanes in sorted(rows.items()):
        result[op]={}
        for lane,blocks in lanes.items():
            assert blocks.keys()==lanes['current'].keys()
            ratios=[x/lanes['current'][b] for b,x in blocks.items()]
            result[op][lane]=dict(time=stats(list(blocks.values())),pairedTimeOverPreviousRelease=stats(ratios),pairsFaster=sum(r<1 for r in ratios))
    return dict(workloads=result,processPeakKiB=apps['rssKiB'],raw=[base.name+'.json',base.name+'-application.json'])
if __name__=='__main__':
    output={p:{s:summarize(p,s) for s in ('screen','confirm')} for p in ('storage-preservation','storage-projection','storage-isolated')}
    OUT.mkdir(exist_ok=True,parents=True)
    (OUT/'comparison.json').write_text(json.dumps(output,sort_keys=True,indent=2)+'\n')
