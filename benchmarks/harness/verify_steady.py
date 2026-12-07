# SPDX-FileCopyrightText: 2022 Muhammad H. Ali (mali5820k)
# SPDX-License-Identifier: MIT
"""Confirm managed-runtime timing plateaus with prespecified per-cell durations from a pilot."""
import argparse
from datetime import datetime, timezone
import gzip
import hashlib
import json
import math
import os
from collections import defaultdict
from pathlib import Path
import random
import statistics
import subprocess
import tempfile
from common import WORK, digest, environment, host, save_raw, atomic_json
from run import JIT_LANGUAGES, checksum, search_data, steady_tail


def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('pilot',type=Path)
    ap.add_argument('--samples',type=int,default=7)
    ap.add_argument('--max-window',type=int,default=2048)
    ap.add_argument('--checkpoint-dir',type=Path)
    args=ap.parse_args()
    if args.samples<6 or args.max_window<32: ap.error('use at least six blocks and a window limit of at least 32')
    payload=gzip.decompress(args.pilot.read_bytes())
    if hashlib.sha256(payload).hexdigest()!=args.pilot.name.split('.')[0]: raise ValueError('incorrect pilot digest')
    pilot=json.loads(payload);machine=host()
    if pilot['host']!=machine or pilot['kind']!='idiomatic':raise ValueError('pilot host or track differs')
    lanes={k:v for k,v in pilot['lanes'].items() if k in JIT_LANGUAGES and v['status']=='built'}
    for name,rec in lanes.items():
        app=WORK/'apps'/name
        for file,sha in rec['artifacts_sha256'].items():
            if digest(app/file)!=sha:raise ValueError('changed pilot artifact: '+str(app/file))
    cpu=pilot['settings']['cpu'];seed=pilot['settings']['seed']
    codes={c['id']:c['code'] for c in pilot['cases']}
    schedule=defaultdict(list)
    for r in pilot['rows']:
        if r['language'] in lanes and r['phase']=='measured':
            key=(r['case'],r['size'],r['language'])
            schedule[key].append(r['ns'])
    widths={k:min(args.max_window,max(32,math.ceil(32_000_000/statistics.median(v)))) for k,v in schedule.items()}
    del schedule
    settings=dict(cpu=cpu,seed=seed,minimum_timed_ns=50_000_000,target_ns_per_window=32_000_000,max_window=args.max_window,
                  relative_median_tolerance=.05,minimum_warmups=256,windows=4,holdout_windows=1)
    out=dict(schema=1,kind='jit-verification',utc=datetime.now(timezone.utc).isoformat(),host=machine,
             settings=settings,lanes=lanes,cases=pilot['cases'],pilot=args.pilot.name,blocks=[],steady_checks=[])
    env=environment();rng=random.Random(1397)
    os.sched_setaffinity(0,{cpu})
    with tempfile.TemporaryDirectory(dir=WORK,prefix='jit-') as dr:
        path=Path(dr)
        for file,data in zip(('haystack','hit','miss'),search_data(seed)):
            (path/(file+'.bin')).write_bytes(data)
        for case,n in sorted({(c,n) for c,n,l in widths}):
            flags={}
            for block in range(args.samples):
                order=[l for l in lanes if (case,n,l) in widths];rng.shuffle(order)
                for position,l in enumerate(order):
                    saved=args.checkpoint_dir/f'{case}-{n}-{block}-{l}.json' if args.checkpoint_dir else None
                    if saved and saved.exists():
                        row=json.loads(saved.read_text());out['blocks'].append(row);flags.setdefault(l,[]).append(row['passed'])
                        continue
                    width=widths[case,n,l];warm=max(width,256);count=warm+4*width
                    (path/'case.input').write_text(f'{codes[case]} {n} {seed} {count}\n')
                    proc=subprocess.run(lanes[l]['run'],cwd=path,env=env,capture_output=True,text=True,timeout=120,check=True)
                    check=checksum(case,n,seed);ops=n*(2 if codes[case] in (1,11) else 1)
                    times=[]
                    for line in proc.stdout.splitlines():
                        ns,op,actual=map(int,line.split())
                        if ns<=0 or actual!=check or op!=ops:raise ValueError((case,n,l,line))
                        times.append(ns)
                    if len(times)!=count:raise ValueError('missing iterations')
                    passed=steady_tail(times[warm:],width);flags.setdefault(l,[]).append(passed)
                    out['blocks'].append(dict(case=case,size=n,language=l,block=block,position=position,operations=ops,
                                              checksum=check,warmups=warm,width=width,ns=times,passed=passed))
                    if saved:atomic_json(saved,out['blocks'][-1])
            for l,passes in flags.items():
                out['steady_checks'].append(dict(case=case,size=n,language=l,passed=sum(passes),blocks=len(passes),verified=all(passes)))
    save_raw(out)
if __name__=='__main__':main()
