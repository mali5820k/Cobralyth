#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 Muhammad H. Ali
# SPDX-License-Identifier: MIT
"""One process per language and workload. Resume only independently verified windows."""
import argparse
from datetime import datetime, timezone
import fcntl
import gzip
import hashlib
import json
import os
from pathlib import Path
import random
import re
import signal
import sys
import time

import campaign
from common import BENCH, RESULTS, atomic_json, digest, encode, host
from deadline import bounded
from http_prepare import AREA
from http_portfolio import topology

# One preselected implementation per language. Use HTTP/1.1 for universal coverage.
SERVERS = dict(clyth='clyth-web-http1', c='c-h2o', cpp='cpp-beast', rust='rust-hyper',
               go='go-net-http', java='java-netty', csharp='kestrel', javascript='node-http')
DURATIONS = dict(http1=900, vector=300, map=300, set=300)
SEED = 110173


def schedule(smoke):
    rng = random.Random(SEED)
    jobs = []
    for case, seconds in DURATIONS.items():
        order = list(SERVERS)
        rng.shuffle(order)
        for lang in order:
            jobs.append(dict(language=lang, workload=case, seconds=4 if smoke else seconds,
                             lane=SERVERS[lang] if case=='http1' else lang))
    return jobs


def cpu_inventory(ids):
    kinds = {}
    for kind in ('core','atom'):
        path = Path('/sys/devices')/('cpu_'+kind)/'cpus'
        if not path.exists():
            continue
        for part in path.read_text().strip().split(','):
            ends = list(map(int, part.split('-')))
            for cpu in range(ends[0],ends[-1]+1):
                kinds[cpu] = kind
    return {str(cpu):dict(info, pmu=kinds.get(cpu,'unknown')) for cpu,info in topology(ids).items()}


def validate(report, job):
    if report['errors'] or report['unsupported'] or len(report['rows']) != 1:
        raise ValueError('missing or failed observation')
    r, = report['rows']
    http = job['workload']=='http1'
    duration = job['seconds']
    if (r['lane']!=job['lane'] or r['duration']!=duration or r['failures'] or
        not duration-.5 <= r['elapsed_ns']/1e9 <= duration+5 or
        r['operations']<=0 or len(r['series'])!=duration+int(http) or
        sum(sum(x['latency_bins'].values()) for x in r['series'])!=r['operations']):
        raise ValueError('incorrect duration, histogram or validation count')
    if job['language'] in ('go','java','csharp','javascript') and not r['gc']['counter_interval']:
        raise ValueError('managed counter interval unavailable')
    if http:
        if (r['protocol']!='http1' or r['connections']!=8 or r['total_dials']!=8 or
            r['streams']!=1 or r['requests']!=r['operations']):
            raise ValueError('persistent HTTP configuration or response count changed')
    elif r['process_exit'] or r['work_unit']!=f"one complete 16,384-element {job['workload']} lifecycle":
        raise ValueError('incorrect collection or exit status')
    return r


def summarize(report, job, sha):
    row = validate(report,job)
    keys = ['operations','operations_per_second','elapsed_ns','p50_us','p99_us','rss_peak_kib',
            'rss_median_kib','server_cpu_ns_per_request','rss_verified','failures']
    summary = {k:row[k] for k in keys}
    summary['cpu_ns_per_operation'] = summary.pop('server_cpu_ns_per_request')
    summary['interval_counts'] = [sum(s['latency_bins'].values()) for s in row['series'][:job['seconds']]]
    summary['tail_count'] = row['operations']-sum(summary['interval_counts'])
    if job['workload']=='http1':
        summary.update(client_busy_fraction=row['client_busy_fraction'],connections=row['connections'])
    return dict(**job,**summary,sha256=sha)


def measure(out, runid, job, cpu, clients):
    name = '-'.join((runid,job['workload'],job['language']))
    target = out/(name+'.json.gz')
    receipt = out/(name+'.sha256')
    if receipt.is_file():
        raw = gzip.decompress(target.read_bytes())
        sha = hashlib.sha256(raw).hexdigest()
        if sha != receipt.read_text().strip():
            raise ValueError('changed observation '+name)
        return summarize(json.loads(raw),job,sha)
    # Never inherit a measurement from a previous attempt without its receipt.
    attempt = name+'-'+str(time.time_ns())
    http = job['workload']=='http1'
    command = [*campaign.PYTHON,str(campaign.HARNESS/'runtime_efficiency.py'),
               '--preflight','--name',attempt,'--cpu',str(cpu),'--client-cpus',','.join(map(str,clients)),
               '--durations',str(job['seconds']),'--lanes',job['lane']]
    command += ['--track','http','--protocol','http1'] if http else ['--track','collection','--collection',job['workload']]
    if bounded(command,job['seconds']+120):
        raise SystemExit('Window failed. Resume with the same ID. Evidence in '+str(AREA/attempt))
    report = campaign.read(AREA/attempt/'partial.json')
    raw = encode(report)
    sha = hashlib.sha256(raw).hexdigest()
    summary = summarize(report,job,sha)
    target.write_bytes(gzip.compress(raw,compresslevel=4,mtime=0))
    if gzip.decompress(target.read_bytes())!=raw:
        raise ValueError('archive did not round-trip')
    pending = receipt.with_suffix('.pending')
    pending.write_text(sha+'\n')
    pending.replace(receipt)
    return summary


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--id',default=datetime.now(timezone.utc).strftime('long-%Y%m%dT%H%M%S%fZ'))
    p.add_argument('--smoke',action='store_true',help='four seconds per cell, excluded from release reporting')
    p.add_argument('--plan',action='store_true')
    p.add_argument('--server-cpu',type=int)
    p.add_argument('--client-cpus')
    p.add_argument('--export-dir', type=Path, help="Import results and build a trusted clyth-docs checkout")
    a = p.parse_args()
    if a.export_dir and (a.smoke or a.plan):
        p.error('Only measured full endurance runs can be exported')
    if not re.fullmatch('[A-Za-z0-9][A-Za-z0-9_.-]{0,79}',a.id):
        p.error('invalid run ID')
    ident = 'endurance-'+a.id
    argv = ['prepare','--id',ident,'--require-all','--tracks','sustained-http,sustained-collection',
            '--implementations',','.join([*SERVERS,*SERVERS.values()])]
    if a.server_cpu is not None:
        argv += ['--server-cpus',str(a.server_cpu)]
    if a.client_cpus:
        argv += ['--client-cpus',a.client_cpus]
    args = campaign.parse(argv)
    cpu, clients = args.server_cpus[0], args.client_cpus
    jobs = schedule(a.smoke)
    seconds = sum(job['seconds'] for job in jobs)
    print(f'{ident} | {len(jobs)} observations | {seconds}s measured | CPU {cpu}, clients {clients}',flush=True)
    if a.plan:
        for job in jobs:
            print(job['workload'],job['language'],job['lane'],job['seconds'])
        return
    directory = campaign.BASE/ident
    directory.mkdir(exist_ok=True,parents=True)
    out = RESULTS / 'endurance' / a.id
    out.mkdir(parents=True,exist_ok=True)
    with (campaign.BASE/'campaign.lock').open('a') as lock:
        try:
            fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        except BlockingIOError:
            raise SystemExit('another campaign is running')
        campaign.execute(args,directory,ident,lock)
        inputs = campaign.read(directory/'inputs.json')
        catalogs = campaign.read(directory/'catalogs.json')
        versions = {lane:rec.get('version') for subset in catalogs.values() for lane,rec in subset.items()}
        metadata = dict(schema=1,id=a.id,smoke=a.smoke,host=host(),frontend=inputs['frontend'],release=inputs['release'],
                        cpu=cpu,clients=clients,topology=cpu_inventory(sorted(os.sched_getaffinity(0))),
                        harness=inputs['code'],versions=versions,seed=SEED,warmup_seconds=3,jobs=jobs,
                        inputs=digest(directory/'inputs.json'),products=digest(directory/'prepared.json'))
        manifest = out/'plan.json'
        if manifest.exists() and manifest.read_bytes()!=encode(metadata):
            raise SystemExit('Endurance inputs changed. Choose a fresh ID.')
        atomic_json(manifest,metadata)
        results = []
        for i,job in enumerate(jobs,1):
            print(campaign.now(),f"[{i}/{len(jobs)}]",job,flush=True)
            row = measure(out,ident,job,cpu,clients)
            results.append(row)
            atomic_json(out/'progress.json',dict(complete=i==len(jobs),results=results))
        if campaign.code_identity()!=inputs['code'] or any(digest(k)!=v for k,v in campaign.read(directory/'prepared.json').items()):
            raise SystemExit('Benchmark inputs changed while measuring')
        atomic_json(out/'summary.json',dict(**metadata,complete=True,results=results))
        if a.export_dir:
            from website_export import export_site
            export_site(a.export_dir, endurance=a.id)
        print('Verified',len(results),'observations in',out/'summary.json',flush=True)


if __name__=='__main__':
    signal.signal(signal.SIGTERM,lambda *_:sys.exit(143))
    main()
