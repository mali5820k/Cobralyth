# SPDX-FileCopyrightText: 2022 Muhammad H. Ali (mali5820k)
# SPDX-License-Identifier: MIT
"""Summarize independent panels using paired block uncertainty and unfiltered medians."""
import json
import random
import os
from statistics import median
from pathlib import Path
OUT=Path(os.environ.get('CLYTH_CLONE_OUTPUT',Path(__file__).resolve().parents[2]/'benchmarks/results/experiments/clone-demand')).resolve()
def interval(values):
    rng=random.Random(13047)
    samples=sorted(median(rng.choices(values,k=len(values))) for _ in range(4000))
    return [round(x,4) for x in [median(values),samples[99],samples[3899]]]
def summarize():
    out={}
    for path in sorted(OUT.glob('*.json')):
        data=json.loads(path.read_bytes())
        if not isinstance(data,dict) or 'samples' not in data:continue
        assert not data.get('failed')
        grouped={}
        for r in data['samples']:
            if r['block']==data.get('warmupBlock',0):continue
            phases=dict(r.get('nsPerOp',r.get('nsPerRow')))
            if r.get('use')=='read':
                phases['clonePlusTwoPasses']=sum(phases[k] for k in ('copy','sequence','permutation'))
            if 'map_get_copy' in phases:phases['clonePlusPass']=phases['map_copy']+phases['map_get_copy']
            for op,ns in phases.items():
                key='/'.join(x for x in (r.get('use'),r['case'],op) if x)
                grouped.setdefault(key,{}).setdefault(r['lane'],{})[r['block']]=ns
        rows={}
        for key,lanes in grouped.items():
            base=lanes['production']; assert len(base)==data['blocks']
            row={}
            for lane,series in lanes.items():
                assert set(series)==set(base)
                row[lane]=dict(nsPerRow=round(median(series.values()),3),ratioToProduction95=interval([series[i]/base[i] for i in base]))
            rows[key]=row
        out[path.stem]=rows
    (OUT/'summary.json').write_text(json.dumps(out,indent=2,sort_keys=True)+'\n')
if __name__=='__main__':summarize()
