# SPDX-FileCopyrightText: 2022 Muhammad H. Ali (mali5820k)
# SPDX-License-Identifier: MIT
"""Separate allocation-call diagnostics; never substitute this build in timing trials."""
import argparse, json, os, shutil, statistics, struct, subprocess, time
from pathlib import Path
from common import ROOT,BENCH,digest,environment
from http_prepare import AREA,DEPS
from http_portfolio import servers,measure
from types import SimpleNamespace

def main():
    ap=argparse.ArgumentParser(description=__doc__);ap.add_argument('--cpu',type=int,default=0);ap.add_argument('--client-cpus',default='8,10,12,13')
    args=ap.parse_args();cpus=[int(x) for x in args.client_cpus.split(',')]
    out=AREA/'allocator';out.mkdir(exist_ok=True);sdk=(ROOT/'dist/clythc').resolve().parents[1];cc=sdk/'libexec/zig-c.sh'
    src=BENCH/'harness/http/allocator.c';env=environment()|dict(TMPDIR=str(AREA/'tmp'),ZIG_GLOBAL_CACHE_DIR=str(out/'cache'),ZIG_LOCAL_CACHE_DIR=str(out/'local'))
    def run(*c):subprocess.run(list(map(str,c)),cwd=out,env=env,check=True)
    run('gcc','-O2','-fPIC','-shared','-DBENCH_GLIBC_INTERPOSE',src,'-o',out/'glibc.so')
    run(cc,'-O2','-g0','-c',src,'-o',out/'observer.o')
    life=AREA/'lifecycle';catalog=json.loads((AREA/'servers.json').read_text());h2=Path(catalog['clyth-h2o']['run'][0]).parent
    with (out/'wire.o').open('wb') as f:subprocess.run(['ar','p',h2/'h2wire.cmod','unit.o'],check=True,stdout=f)
    for name,source,extra in [('c',BENCH/'c/lifecycle/vector.c',[]),('clyth',life/'program.ll',[sdk/'lib/platform.o',sdk/'lib/standard.o']),
            ('clyth-h2o',h2/'server.ll',[sdk/'lib/platform.o',sdk/'lib/standard.o',out/'wire.o'])]:
        app=out/(name+'.o');run(cc,'-O2','-g0','-ffunction-sections','-fdata-sections','-Wno-override-module','-I'+str(ROOT/'third-party/cc'),'-c',source,'-o',app)
        objects=[]
        for i,obj in enumerate([app,*extra]):
            renamed=out/(name+str(i)+'.o');flags=[]
            for sym in ('malloc','calloc','realloc','free'):flags+=['--redefine-sym',sym+'=bench_'+sym]
            run('objcopy',*flags,obj,renamed);objects.append(renamed)
        allocator=list((sdk/'lib').glob('allocator.o')) if name!='c' else []
        run(cc,'-O2','-g0','-Wl,--gc-sections',*objects,out/'observer.o',*allocator,'-o',out/name)
    def counters(page):
        return list(struct.unpack('=12Q',page.read_bytes()[:96]))
    def memory(pid):
        try:lines=Path(f'/proc/{pid}/smaps_rollup').read_text().splitlines()
        except OSError as err:return dict(unavailable=str(err))
        fields={'Rss:','Pss:','Private_Clean:','Private_Dirty:','Anonymous:','Swap:'}
        return {parts[0].rstrip(':')+'_kib':int(parts[1]) for line in lines
                if (parts:=line.split()) and parts[0] in fields}
    results={}
    collection=json.loads((life/'apps.json').read_text());http=json.loads((AREA/'servers.json').read_text())
    for k in ('c','cpp','rust','clyth','clyth-h2o','cpp-beast','rust-hyper'):
        if (collection if k in collection else http).get(k,{}).get('status')!='built':
            results[k]=dict(unavailable='Benchmark application was unavailable');continue
        page=out/(k+'.page');e=env|{'BENCH_ALLOC_PAGE':str(page)}
        dynamic=k in ('cpp','rust','cpp-beast','rust-hyper')
        scope='dynamic glibc malloc-family symbol interposition' if dynamic else 'direct malloc-family references in application, standard and module objects'
        exe=Path((collection if k in collection else http)[k]['run'][0]) if dynamic else out/k
        if dynamic:e['LD_PRELOAD']=str(out/'glibc.so')
        release_counters={}
        if k in collection:
            proc=subprocess.run(['taskset','-c',str(args.cpu),exe,'3'],env=e,capture_output=True,text=True,check=True)
            ops=sum(sum(map(int,line.split()[1:])) for line in proc.stdout.splitlines())
            counts=counters(page);scope+='; includes startup, all batches and exit'
        else:
            d=out/(k+'-run');d.mkdir(exist_ok=True);rec=http[k]|{'run':[str(exe)]}
            proto='h2' if k=='clyth-h2o' else 'http1'
            # Keep preload on the server only. Client diagnostics are independent.
            with servers(k,rec,proto,[args.cpu],e,d) as (ps,ports,boot):
                before=counters(page)
                ready_mem=memory(ps[0].pid)
                m=measure(ps,ports,[args.cpu],proto,8,8 if proto=='h2' else 1,
                    SimpleNamespace(client_cpus=cpus,warm=1.,duration=3.,sustained=False),d,env)
                drained=counters(page)
                drained_mem=memory(ps[0].pid)
                ops=m['requests']+m['warmup']['requests']+8
            final=counters(page)
            counts=[b-a for a,b in zip(before,final)]
            release_counters=dict(before_client=before,after_client=drained,after_process_exit=final,
                                  ready_smaps_rollup=ready_mem,after_client_smaps_rollup=drained_mem,
                                  exits=boot['exits'])
            scope+='; from listener readiness through eight priming requests, warmup, measurement, disconnect and process termination'
        if not sum(counts[:3]) or not counts[3]:raise ValueError('observer inactive: '+k)
        results[k]=dict(scope=scope,operations=ops,server_cpu=args.cpu,load_cpus=cpus if k not in collection else [],
              observer_sha256=digest(src),observer_binary_sha256=digest(out/('glibc.so' if dynamic else 'observer.o')),
              qualifying_timing=False,counter_order=['malloc','calloc','realloc','free'],calls=counts[:4],requested_bytes=counts[4:8],
              timed_allocator_call_ns=counts[8:],clock='CLOCK_MONOTONIC surrounding each observed call, includes clock/observer perturbation',
              requested_bytes_per_operation=sum(counts[4:8])/ops,calls_per_operation=sum(counts[:3])/ops,
              allocator_ns_per_operation=sum(counts[8:])/ops,observed_executable_sha256=digest(exe),
              **release_counters)
    results['c-h2o']=dict(unavailable='Existing frozen native C comparator is statically linked and stripped. Dynamic interposition would miss its allocator.')
    # All observer binaries and receipts are complete. These private Zig caches
    # are regenerable and otherwise overlap the publication verifier's scratch.
    for cache in (out/'local',out/'cache'):
        if cache.is_dir():shutil.rmtree(cache)
    result_path=out/'allocation-diagnostics.json'
    pending=result_path.with_suffix('.pending')
    pending.write_text(json.dumps(results,indent=2)+'\n')
    pending.replace(result_path)
if __name__=='__main__':main()
