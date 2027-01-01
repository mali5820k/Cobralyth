# SPDX-FileCopyrightText: 2022 Muhammad H. Ali (mali5820k)
# SPDX-License-Identifier: MIT
"""Offline release benchmark coordinator. Each timing job owns an immutable raw outbox."""
import argparse
import fcntl
import gzip
import hashlib
import json
import math
import os
from pathlib import Path
import re
import threading
import shutil
import subprocess
import sys
import time
from datetime import datetime, timezone

from common import COMPILER, benchmark_release, bundled_http_inputs, BENCH, RESULTS, CONFIG, LANGS, ROOT, WORK, atomic_json, digest, encode, environment, host
from http1 import LANES as SEQUENTIAL
from http_prepare import AREA, SPEC
from http_portfolio import SYNC, topology

HARNESS = BENCH/'harness'
BASE = ROOT/'.build/benchmark-campaigns'
TRACKS = ('matrix','native','h2o','concurrent','sustained-collection','sustained-http')
SERVERS = {k:v[0] for k,v in SEQUENTIAL.items()} | {k:v[0] for k,v in SPEC.items()} | {'c-h2o':'c','clyth-h2o':'clyth','clyth-web-http1':'clyth'}
SERVERS['kestrel-native-aot'] = 'csharp-aot'
PYTHON = [sys.executable, '-B']
def now():
    return datetime.now(timezone.utc).isoformat()

def read(path):
    return json.loads(path.read_bytes())

def csv_arg(value):
    return value.split(',')

def cpus(value):
    return [int(i) for i in csv_arg(value)]

def parse(argv=None):
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action', nargs='?', default='run', choices=('prepare','run','publish','plan'))
    parser.add_argument('--id',help='persistent resume ID; defaults to a new timestamped run')
    parser.add_argument('--tracks',type=csv_arg,help=','.join(TRACKS))
    parser.add_argument('--languages',type=csv_arg,help=','.join(LANGS))
    parser.add_argument('--implementations',type=csv_arg,help='exact collection or server IDs, comma separated')
    parser.add_argument('--case',action='append',choices=[x['id'] for x in CONFIG['cases']],help='individual matrix case; selects the matrix track by default')
    parser.add_argument('--server-cpus',type=cpus)
    parser.add_argument('--client-cpus',type=cpus)
    parser.add_argument('--samples',type=int)
    parser.add_argument('--efficiency-seconds',type=cpus,default=[12],metavar='N[,N]',
                        help='measured seconds per sustained test (default 12, use 4,12 for historical comparison)')
    parser.add_argument('--maven',type=Path)
    parser.add_argument('--fetch',action='store_true',help='permit dependency downloads during prepare')
    parser.add_argument('--require-all',action='store_true',help='fail preparation if a selected implementation is unavailable')
    parser.add_argument('--export-dir', type=Path, help="Import results and build a trusted clyth-docs checkout")
    a=parser.parse_args(argv)
    if a.export_dir and a.action not in ('run', 'publish'):
        parser.error('--export-dir requires run or publish')
    if (not a.efficiency_seconds or min(a.efficiency_seconds)<1 or
            len(set(a.efficiency_seconds))!=len(a.efficiency_seconds)):
        parser.error('use distinct positive whole seconds for --efficiency-seconds')
    if a.fetch and a.action!='prepare':parser.error('only prepare may download dependencies')
    if a.require_all and a.action!='prepare':parser.error('--require-all applies to prepare')
    if a.action=='publish':
        if not a.id:parser.error('publish requires --id RUN')
        return a
    a.tracks=a.tracks or (['matrix'] if a.case else list(TRACKS))
    a.languages=a.languages or list(LANGS)
    if 'csharp' in a.languages and 'csharp-aot' not in a.languages:a.languages.append('csharp-aot')
    a.samples=a.samples if a.samples is not None else 6
    if not 1<=a.samples<=6:parser.error('choose one to six blocks')
    for items,allowed in ((a.tracks,TRACKS),(a.languages,LANGS),(a.implementations or [],set(SERVERS)|set(LANGS))):
        if set(items)-set(allowed) or len(set(items))!=len(items):parser.error('unknown or repeated selection: '+str(items))
    available=sorted(os.sched_getaffinity(0))
    unique={}
    for cpu,info in topology(available).items():unique.setdefault((info['physical_package_id'],info['core_id']),cpu)
    physical=list(unique.values())
    a.server_cpus=a.server_cpus or physical[:min(4,max(1,len(physical)//2))]
    keys=topology(a.server_cpus)
    used={(v['physical_package_id'],v['core_id']) for v in keys.values()}
    a.client_cpus=a.client_cpus or [v for k,v in unique.items() if k not in used][:4]
    allids=a.server_cpus+a.client_cpus
    if set(allids)-set(available) or len({(v['physical_package_id'],v['core_id']) for v in topology(allids).values()})!=len(allids):parser.error('choose available, disjoint physical cores')
    if any(k in a.tracks for k in ('concurrent','h2o','sustained-http')) and not a.client_cpus:parser.error('HTTP requires separate load generator cores')
    if 'concurrent' in a.tracks and len(a.server_cpus)<4:parser.error('four server cores required for release sweep')
    if not a.maven and not shutil.which('mvn'):
        bundled=sorted((ROOT/'.build/stdlib-qualification/maven-bootstrap').glob('apache-maven-*/bin/mvn'))
        if bundled:a.maven=bundled[-1]
    if a.maven:a.maven=a.maven.resolve()
    return a

def run_tool(script,*args,**kwargs):
    return subprocess.run([*PYTHON,str(HARNESS/script),*map(str,args)],check=True,**kwargs)

def bootstrap_selection(a):
    lanes=[k for k in LANGS if k in a.languages and (not a.implementations or k in a.implementations)]
    servers=[k for k,v in SERVERS.items() if v in a.languages and (not a.implementations or k in a.implementations)]
    return lanes,servers

def build_apps(a,lanes,servers,env,area):
    from build import build
    is_http=bool(set(a.tracks)&{'concurrent','sustained-http','h2o'})
    maven=['--maven',a.maven] if a.maven else []
    if a.fetch and is_http and (a.maven or shutil.which('mvn')) and any(k.startswith('java-') for k in servers):
        run_tool('prepare_java.py',*maven,env=env)
    collection=build(lanes) if 'matrix' in a.tracks and lanes else {}
    if any(rec['status']=='failed' for rec in collection.values()):
        raise ValueError('application build failed: '+str({k:r.get('reason') for k,r in collection.items() if r['status']=='failed'}))
    if is_http and servers:
        run_tool('http_prepare.py','--campaign-products',area/'h2-apps','--lanes',','.join(servers),*maven,*(['--fetch'] if a.fetch else []),env=env)
        inventory=read(AREA/'servers.json')
        failures={k:inventory[k].get('reason') for k in servers if inventory[k]['status']=='failed'}
        if failures:raise ValueError('server build failed: '+str(failures))
    life=lanes[:] if 'sustained-collection' in a.tracks else []
    if 'sustained-http' in a.tracks:
        life.extend(k for k in ('go-net-http','go-fiber') if k in servers and read(AREA/'servers.json')[k]['status']=='built')
        if any(k.startswith('java-') for k in servers):life.append('java')
    if life:run_tool('lifecycle_build.py','--lanes',','.join(sorted(set(life))),env=env)
    return collection

def code_identity():
    h=hashlib.sha256()
    for path in [ROOT/'benchmark.sh',ROOT/'third-party.lock',ROOT/'third-party/cc/cc.h',ROOT/'third-party/rapidhash/rapidhash.h',ROOT/'third-party/h2o-bench/SHA256SUMS']:
        h.update(encode([str(path.relative_to(ROOT)),digest(path)]))
    h.update(encode(bundled_http_inputs()))
    release=benchmark_release()
    for f in (COMPILER, release/'libexec/clythc-core', release/'target-library.json'):
        h.update(encode([f.name, digest(f)]))
    for root in [HARNESS,BENCH/'configs',*(BENCH/k for k in LANGS if (BENCH/k).is_dir())]:
        for p in sorted(root.rglob('*')):
            if p.is_file() and '__pycache__' not in p.parts:
                h.update(encode([str(p.relative_to(ROOT)),digest(p)]))
    return h.hexdigest()

def app_files(rec):
    for arg in rec.get('run',[]):
        for member in arg.split(os.pathsep):
            path=Path(member)
            if not path.is_absolute():continue
            if path.is_file():yield path
            elif path.is_dir():yield from path.rglob('*.class')

def disk_bytes(path):
    return int(subprocess.check_output(['du','-s','-B1',path],text=True).split()[0])

def completed_trials(name, area, runid):
    if name.startswith('matrix-'):
        return sum(1 for _ in (area/'blocks'/name[7:]).glob('*-*-*.json'))
    if name.startswith('steady-'):
        return sum(1 for _ in (area/'blocks'/name).glob('*.json'))
    if name=='sequential':
        return sum(1 for _ in (area/'blocks/http1').glob('*.json'))
    if name=='concurrent':
        return sum(1 for _ in (AREA/(runid+'-concurrent')).glob('*/complete.json'))
    if name.startswith('eff-'):
        return sum(1 for _ in (AREA/(runid+'-'+name)).glob('*/measurement.json'))
    if name=='client-capacity':
        return sum(1 for _ in (area/'capacity').glob('*/*/block.json'))
    if name=='h2o':
        return sum(1 for _ in (area/'h2o').glob('block-*.json'))
    if name=='matched' and (area/'native/suite.json').exists():
        return len(read(area/'native/suite.json')['groups'])
    return 0

def active_implementation(outbox):
    status=outbox/'active.txt'
    return status.read_text().strip() if status.exists() else 'group setup or aggregation'


def run_logged(command,env,log,lock,progress):
    # Keep the single-run lock alive in the worker if the coordinator dies.
    with subprocess.Popen(command,cwd=ROOT,env=env,stdout=log,stderr=subprocess.STDOUT,
                          pass_fds=(lock.fileno(),)) as worker:
        while True:
            try:return worker.wait(timeout=5)
            except subprocess.TimeoutExpired:progress()

def main():
    a=parse()
    runid=a.id or datetime.now(timezone.utc).strftime('suite-%Y%m%dT%H%M%S%fZ')
    if not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_.-]{0,127}',runid):raise ValueError('invalid campaign ID')
    area=BASE/runid
    if a.action=='publish' and not (area/'inputs.json').is_file():
        raise SystemExit('No captured input manifest for campaign '+runid)
    area.mkdir(parents=True,exist_ok=True)
    with (BASE/'campaign.lock').open('a') as lock:
        try:fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        except BlockingIOError:raise SystemExit('another benchmark campaign is running')
        if a.action=='publish':
            from campaign_export import export
            export(area)
            print(RESULTS/'latest.json')
        else:
            execute(a,area,runid,lock)
        if a.export_dir:
            from website_export import export_site
            export_site(a.export_dir, campaign=runid)

def execute(a,area,runid,lock):
    env=environment()|{'PYTHONDONTWRITEBYTECODE':'1'}
    lanes,servers=bootstrap_selection(a)
    started=time.monotonic()
    cpu=a.server_cpus[0];server_mask=','.join(map(str,a.server_cpus));client_mask=','.join(map(str,a.client_cpus))
    base_args=[*PYTHON]
    jobs=[]
    def add(name,script,*args,weight=1,mask=None):
        command=[*base_args,str(HARNESS/script),*map(str,args)]
        if mask is not None:command=['taskset','-c',str(mask),*command]
        jobs.append((name,command,weight))
    matrix=area/'matrix.json'
    if 'matrix' in a.tracks and lanes:
        cases=a.case or [x['id'] for x in CONFIG['cases']]
        for i,case in enumerate(cases):
            add('matrix-'+case,'run.py','--manifest',matrix,'--checkpoint-dir',area/'blocks'/case,'--languages',','.join(lanes),'--case',case,
                '--cpu',cpu,'--samples',a.samples,'--sizes','16384','--iterations',32,'--warmups',4,'--steady-window',8,
                *(['--jit-startup'] if i==0 else []),weight=2)
    if 'native' in a.tracks and {'clyth','c'}<=set(lanes):
        add('matched','native_suite.py','--compiler',COMPILER,'--resume','--output',area/'native','--pairs',6*math.ceil(a.samples/6),weight=24,mask=cpu)
        add('matched-import','import_campaign.py',area/'native')
    if 'h2o' in a.tracks and 'clyth-h2o' in servers:
        add('h2o','h2/benchmark_h2o.py','--resume','--work',area/'h2o','--clyth','@h2o','--server-cpu',cpu,'--client-cpu',a.client_cpus[0],'--pairs',a.samples,*(['--upstream',area/'h2-apps/c-file','--upstream-inline',area/'h2-apps/c-inline'] if 'c-h2o' in servers else []),weight=a.samples)
        add('h2o-import','import_campaign.py','--h2',area/'h2o/h2o-pair.json','--h2-provenance',area/'h2-provenance.json')
    if 'concurrent' in a.tracks and servers:
        add('concurrent','http_portfolio.py','--lanes',','.join(servers),'--name',runid+'-concurrent','--workers','1,4',
            '--samples',a.samples,'--connections','8','--one-load','--warm','0.25','--duration','0.5',
            '--server-cpus',server_mask,'--client-cpus',client_mask,weight=len(servers)*a.samples*4.8)
    durations=a.efficiency_seconds
    for track,impl,protocol in [('collection',lanes,None),('http',[k for k in servers if k not in SYNC],'h2'),('http',[k for k in servers if k not in SYNC],'http1')]:
        if 'sustained-'+track not in a.tracks or not impl:continue
        for duration in durations:
            label='-'.join(filter(None,['eff',track,protocol,str(duration)]))
            add(label,'runtime_efficiency.py','--track',track,'--lanes',','.join(impl),'--cpu',cpu,'--client-cpus',client_mask,
                '--durations',duration,'--name',runid+'-'+label,*(['--protocol',protocol] if protocol else []),weight=(duration+4)*len(impl))
    if not jobs:raise SystemExit('selection has no applicable workloads')
    if a.action=='plan':
        for name,command,_ in jobs:print(name,subprocess.list2cmdline(command))
        return
    release=benchmark_release()
    print('Benchmark compiler', COMPILER, release.name, digest(release/'libexec/frontend'), flush=True)
    manifest=area/'inputs.json'
    tools={}
    for tool,flag in [('go','version'),('gcc','--version'),('g++','--version'),('rustc','-Vv'),('java','--version'),('dotnet','--info'),('node','--version')]:
        exe=shutil.which(tool)
        tools[tool]=dict(path=exe,sha256=digest(exe),version=subprocess.check_output([exe,flag],env=env,stderr=subprocess.STDOUT,text=True).strip()) if exe else dict(unavailable='missing from PATH')
    inputs=dict(release=release.name,frontend=digest(release/'libexec/frontend'),code=code_identity(),host=host(),toolchains=tools,
        commands=jobs,servers=servers,lanes=lanes,suite_version=2,samples=a.samples,server_cpus=a.server_cpus,client_cpus=a.client_cpus)
    if manifest.exists() and encode(inputs)!=manifest.read_bytes():
        raise SystemExit(f"Campaign {runid} has different recorded inputs. For fresh measurements, run ./benchmark.sh run without --id. To publish the saved receipts, use ./benchmark.sh publish --id {runid}.")
    atomic_json(manifest,inputs)
    if not (area/'prepared.json').exists():
        print(f'[0/{len(jobs)}] Building applications | {now()} | estimated total 8–15 minutes',flush=True)
        stopped=threading.Event()
        build_status=area/'active.txt'
        env['CLYTH_BENCH_ACTIVE']=str(build_status)
        os.environ['CLYTH_BENCH_ACTIVE']=str(build_status)
        def build_progress():
            while not stopped.wait(5):
                print(f'[0/{len(jobs)} complete] build | {active_implementation(area)} | elapsed {time.monotonic()-started:.0f}s | estimated remaining {sum(j[2] for j in jobs)+25:.0f}s',flush=True)
        watcher=threading.Thread(target=build_progress,daemon=True)
        watcher.start()
        try:
            collection=build_apps(a,lanes,servers,env,area)
        finally:
            stopped.set()
            watcher.join()
        atomic_json(matrix,collection)
        products={str(matrix):digest(matrix)}
        for k,rec in collection.items():
            for file in rec.get('artifacts_sha256',{}):
                path=WORK/'apps'/k/file;products[str(path)]=digest(path)
        selected_catalogs={}
        for path,selection in [(AREA/'servers.json',servers),(AREA/'lifecycle/apps.json',lanes)]:
            if path.exists():
                selected_catalogs[str(path)]={k:v for k,v in read(path).items() if k in selection}
                for lane,rec in selected_catalogs[str(path)].items():
                    if lane in selection:
                        for p in app_files(rec):products[str(p)]=digest(p)
        atomic_json(area/'catalogs.json',selected_catalogs)
        for lane in servers:
            p=AREA/'lifecycle'/(lane+'-app')
            if p.exists() and lane in ('go-net-http','go-fiber'):products[str(p)]=digest(p)
        agent=AREA/'lifecycle/metrics.jar'
        if agent.exists() and any(k.startswith('java') for k in servers):products[str(agent)]=digest(agent)
        if (AREA/'deps/load').exists():products[str(AREA/'deps/load')]=digest(AREA/'deps/load')
        atomic_json(area/'prep-time.json',dict(seconds=time.monotonic()-started,finished=now()))
        atomic_json(area/'prepared.json',products)
    for path,subset in read(area/'catalogs.json').items():
        current=read(Path(path))
        if any(current.get(k)!=v for k,v in subset.items()):raise ValueError('prepared implementation catalog changed: '+path)
    for path,sha in read(area/'prepared.json').items():
        if digest(path)!=sha:raise ValueError('prepared artifact changed: '+path)
    if a.action=='prepare':
        if a.require_all:
            catalogs = read(area/'catalogs.json')
            checks = []
            if 'matrix' in a.tracks:
                checks.append(('matrix', lanes, read(matrix)))
            if set(a.tracks) & {'concurrent','sustained-http','h2o'}:
                checks.append(('HTTP', servers, catalogs.get(str(AREA/'servers.json'), {})))
            if 'sustained-collection' in a.tracks:
                checks.append(('lifecycle', lanes, catalogs.get(str(AREA/'lifecycle/apps.json'), {})))
            failures = []
            for group, chosen, catalog in checks:
                for lane in chosen:
                    record = catalog.get(lane, {})
                    if record.get('status') != 'built':
                        failures.append(f"{group} {lane}: {record.get('reason') or record.get('status') or 'no build receipt'}")
            if failures:
                raise SystemExit('Preparation incomplete:\n'+'\n'.join(failures))
        print('Prepared',area)
        return
    receipts=area/'receipts';receipts.mkdir(exist_ok=True)
    reused=sum((receipts/(name+'.json')).is_file() for name,_,_ in jobs)
    if reused:
        print(f"Resuming {runid}: {reused}/{len(jobs)} groups already completed; {len(jobs)-reused} groups to execute.",flush=True)
    telemetry=area/'resources.json'
    resources=read(telemetry) if telemetry.exists() else dict(first_started=now(),active_seconds=0,disk_scope='campaign',disk_start=disk_bytes(area))
    atomic_json(telemetry,resources)
    for ix,(name,command,weight) in enumerate(jobs):
        done=receipts/(name+'.json')
        if done.exists():
            for file in read(done)['raw']:
                path=Path(file)
                if hashlib.sha256(gzip.decompress(path.read_bytes())).hexdigest()!=path.name.split('.')[0]:
                    raise ValueError('completed raw receipt was modified: '+file)
            continue
        if name=='h2o':
            rec=read(AREA/'servers.json')['clyth-h2o'];exe=Path(rec['run'][0]);command=[str(exe) if v=='@h2o' else v for v in command]
            provenance=read(area/'h2-apps/provenance.json') if 'c-h2o' in servers else {}
            provenance.update(read(exe.parent/'provenance.json'))
            atomic_json(area/'h2-provenance.json',provenance)
        outbox=area/'jobs'/name;outbox.mkdir(exist_ok=True,parents=True)
        env['CLYTH_BENCH_RESULTS']=str(outbox)
        env['CLYTH_BENCH_ACTIVE']=str(outbox/'active.txt')
        began=time.monotonic()
        remaining=sum(j[2] for j in jobs[ix+1:])
        def report_progress():
            elapsed=time.monotonic()-began
            finished=completed_trials(name,area,runid)
            total=0
            if name=='concurrent':
                inventory=read(AREA/'servers.json')
                total=2*a.samples*sum(len(inventory[k]['protocols']) for k in servers if inventory[k]['status']=='built')
            estimate=elapsed*(total-finished)/finished if 0<finished<=total else max(1,weight-elapsed)
            print(f'[{ix}/{len(jobs)} complete] {name} | {active_implementation(outbox)} | {finished} committed trial blocks | elapsed {time.monotonic()-started:.0f}s | estimated remaining {remaining+estimate+10:.0f}s',flush=True)
        report_progress()
        with (outbox/'execution.log').open('a') as log:
            status=run_logged(command,env,log,lock,report_progress)

        elapsed=time.monotonic()-began
        resources['active_seconds']+=elapsed;atomic_json(telemetry,resources)
        if status:raise SystemExit(f'{name} exited {status}. See {outbox}/execution.log. Repeat the same command to resume.')
        raw=list((outbox/'raw').glob('*.json.gz'))
        if len(raw)>1:
            # A crash after raw commit can leave two identical trial sets with
            # different capture timestamps. Only the successful attempt is published.
            raw=[max(raw,key=lambda p:p.stat().st_mtime_ns)]
        atomic_json(done,dict(command=command,seconds=elapsed,weight=weight,raw=[str(p) for p in raw]))
    from campaign_export import export
    result=export(area)
    if any(g['status']!='completed' for g in result['groups'].values()):
        raise ValueError('incomplete measured groups')
    if reused==len(jobs) and (area/'finished.json').exists():
        print(f"Verified and republished saved measurements for {runid}. No benchmark groups ran. For a fresh run use ./benchmark.sh run without --id.",flush=True)
        return
    end_bytes=disk_bytes(area)
    atomic_json(area/'finished.json',dict(**resources,finished=now(),elapsed_wall_seconds=time.monotonic()-started,
        disk_end=end_bytes,campaign_bytes=end_bytes,publication=str(RESULTS)))
    print(f"Complete in {time.monotonic()-started:.1f}s | {RESULTS/'latest.json'}",flush=True)
if __name__=='__main__':main()
