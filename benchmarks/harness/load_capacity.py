# SPDX-FileCopyrightText: 2022 Muhammad H. Ali (mali5820k)
# SPDX-License-Identifier: MIT
"""Paired client-core sensitivity at a fixed high-concurrency operating point."""
import argparse
import json
import random
import statistics
from pathlib import Path
from types import SimpleNamespace

from common import atomic_json, digest, environment
from http_portfolio import SYNC, cpu_list, measure, servers
from http_prepare import AREA, DEPS

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--server-cpus',type=cpu_list,required=True)
    p.add_argument('--client-cpus',type=cpu_list,required=True)
    p.add_argument('--lanes',required=True)
    p.add_argument('--samples',type=int,required=True)
    p.add_argument('--output',type=Path,required=True)
    a=p.parse_args()
    full=a.client_cpus
    report=dict(schema_version=1,load_sha256=digest(DEPS/'load'),lanes={},client_cpus=full,
                policy='Paired half-width/full-width load generators at fixed server placement. Report observed end-to-end rates. No estimate of standalone server saturation.')
    if len(full)<2:
        atomic_json(a.output,report|dict(unavailable='two separate client cores required'));return
    half=full[:max(1,len(full)//2)]
    inventory=json.loads((AREA/'servers.json').read_text())
    env=environment()
    jobs=[(k,proto,w) for k in a.lanes.split(',') if k not in SYNC and inventory[k]['status']=='built'
          for proto in inventory[k]['protocols'] for w in sorted({1,min(4,len(a.server_cpus))})]
    for block in range(a.samples):
        random.Random(773+block).shuffle(jobs)
        for lane,proto,w in jobs:
            key=f'{lane}-{proto}-{w}';path=a.output.parent/'capacity'/key/str(block);path.mkdir(exist_ok=True,parents=True)
            saved=path/'block.json'
            if saved.exists():rows=json.loads(saved.read_text())
            else:
                rows={}
                for cores in ([half,full] if block%2==0 else [full,half]):
                    mask='full' if cores==full else 'half'
                    args=SimpleNamespace(warm=.6,duration=1.5,sustained=False,client_cpus=cores)
                    area=path/mask;area.mkdir(exist_ok=True)
                    with servers(lane,inventory[lane],proto,a.server_cpus[:w],env,area) as (processes,ports,boot):
                        result=measure(processes,ports,a.server_cpus[:w],proto,32,8 if proto=='h2' else 1,args,area,env)
                    rows[mask]={k:result[k] for k in ('requests','failures','requests_per_second','client_busy_fraction','rss_verified','p99_us')}
                atomic_json(saved,rows)
            entry=report['lanes'].setdefault(key,dict(protocol=proto,workers=w,connections=32,server_cpus=a.server_cpus[:w],half=half,full=full,blocks=[]))
            entry['blocks'].append(rows)
    for cell in report['lanes'].values():
        ratios=[b['full']['requests_per_second']/b['half']['requests_per_second'] for b in cell['blocks']]
        cell['median_full_over_half']=statistics.median(ratios)
        busy=statistics.median(b['full']['client_busy_fraction'] for b in cell['blocks'])
        cell['conclusion']=('insufficient repetitions' if len(ratios)<6 else 'client capacity sensitive' if
            cell['median_full_over_half']>1.05 or busy>=0.85 else 'no material client sensitivity observed at this operating point')
    atomic_json(a.output,report)
if __name__=='__main__':main()
