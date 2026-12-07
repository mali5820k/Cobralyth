#!/usr/bin/env python3
"""Compact final structural/clean-build results, retaining raw samples separately."""
import argparse,csv,json,statistics
from pathlib import Path
p=argparse.ArgumentParser();p.add_argument('--builds',type=Path,required=True);a=p.parse_args();r=Path(__file__).resolve().parents[1];out=r/'results';d=json.loads(a.builds.read_text());assert d['status']=='PASS'
summary={}
for lane in ['baseline','candidate']:
 xs=[x for x in d['samples'] if x['lane']==lane]
 summary[lane]={k:statistics.median(x[k] for x in xs) for k in ['wall_seconds','user_seconds','system_seconds','peak_child_rss_kib']}
 summary[lane].update(llvm=xs[-1]['footprint'],source_sha256=xs[0]['source_sha256'],stripped_sha256=xs[0]['stripped_sha256'],llvm_units=len(xs[0]['unit_ir_hashes']),samples=[x['wall_seconds'] for x in xs])
b=summary['baseline'];c=summary['candidate'];metrics=[]
for label,before,after in [('Clean self-build median (s)',b['wall_seconds'],c['wall_seconds']),('User CPU median (s)',b['user_seconds'],c['user_seconds']),('System CPU median (s)',b['system_seconds'],c['system_seconds']),('Largest child RSS median (KiB)',b['peak_child_rss_kib'],c['peak_child_rss_kib'])]:metrics.append(dict(metric=label,before=before,after=after,change_percent=100*(after/before-1)))
for k in ['bytes','instructions','functions','pending_loads','cleanup_labels','block_labels']:
 before=b['llvm'][k];after=c['llvm'][k];metrics.append(dict(metric='LLVM '+k,before=before,after=after,change_percent=100*(after/before-1)))
(out/'final-measurements.json').write_text(json.dumps(dict(status='PASS',lanes=summary,speedup=b['wall_seconds']/c['wall_seconds'],cpus=d['cpus'],metrics=metrics,method=d['method']),indent=2))
with (out/'final-measurements.csv').open('w') as f:w=csv.DictWriter(f,fieldnames=list(metrics[0]));w.writeheader();w.writerows(metrics)
(out/'interleaved-builds.json').write_text(json.dumps(d,indent=2))
print(json.dumps(summary,indent=2))
