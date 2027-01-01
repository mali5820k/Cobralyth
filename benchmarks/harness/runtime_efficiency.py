# SPDX-FileCopyrightText: 2022 Muhammad H. Ali (mali5820k)
# SPDX-License-Identifier: MIT
"""Whole-process sustained collection and HTTP measurements with per-second time series."""
import argparse, collections, contextlib, hashlib, json, math, os, random, re, statistics, subprocess, threading, time
from datetime import datetime, timezone
from pathlib import Path
from common import ROOT,BENCH,environment,host,save_raw,digest,atomic_json
from http_prepare import AREA,DEPS
from http_environment import envelope
from http_portfolio import cpu_list,topology,proc_usage,servers,measure,terminate
from types import SimpleNamespace

def quantiles(hist,sub):
    n=sum(hist.values());out={}
    for p in (50,95,99,99.9,99.99):
        if (p==99.9 and n<10000) or (p==99.99 and n<100000):continue
        target=math.ceil(p*n/100);c=0
        for k,v in sorted(hist.items()):
            c+=v
            if c<target:continue
            if k==32*32-1 and sub==32 or k==255 and sub==8:break
            if sub==32:
                exp=k//32; upper=math.ceil((1+(k%32+1)/32)*2**exp)
            elif k<16: upper=k+1
            else:
                shift=(k-8)//8;mant=k-shift*8;upper=(mant+1)*2**shift
            out['p'+str(p).replace('.','')+'_us']=upper/1000;break
    return out

def gc_trace(lane,path,start_ms,stop_ms,launch_ms):
    # One-Hz process counters are bracketed by actual observation timestamps.
    f=path/'gc-0.log';samples=[]
    if f.exists():
        for line in f.read_text().splitlines():
            if line.startswith('{'):record=json.loads(line)
            else:
                vals=list(map(int,line.split()))
                if len(vals)!=9:continue
                t,alloc,g0,g1,g2,pause,live,committed,frag=vals
                record=dict(unix_ms=t,allocated_bytes=alloc,collections=g0,gen1_inclusive=g1,gen2_inclusive=g2,
                            pause_ns=pause,heap_used_bytes=live,last_gc_heap_bytes=committed,fragmented_bytes=frag)
            if start_ms<=record['unix_ms']<=stop_ms:samples.append(record)
    metrics={};scope=None
    if len(samples)>=2:
        a,b=samples[0],samples[-1];dt=(b['unix_ms']-a['unix_ms'])/1000
        scope=dict(start_unix_ms=a['unix_ms'],end_unix_ms=b['unix_ms'],seconds=dt)
        if dt<=0:raise ValueError('nonpositive GC counter observation interval')
        for key in ('allocations','frees','allocated_bytes','collections','pause_ns','gc_cpu_ns'):
            if a.get(key) is not None and b.get(key) is not None and b[key]>=a[key]:
                metrics[key]=b[key]-a[key]
        if 'allocated_bytes' in metrics:metrics['allocated_bytes_per_second']=metrics['allocated_bytes']/dt
        if 'collections' in metrics:metrics['collections_per_second']=metrics['collections']/dt
    # Java unified logging has GC-attributed CPU per completed pause. It excludes concurrent work.
    log=path/'jvm-0.log'
    if log.exists():
        logs=log.open(errors='replace')
        events=[]
        for line in logs:
            m=re.search(r'^\[(\d+)ms\].*GC\((\d+)\) Pause .* ([0-9.]+)ms$',line)
            if m and start_ms<=launch_ms+int(m[1])<=stop_ms:events.append(dict(uptime_ms=int(m[1]),gc_id=int(m[2]),pause_ms=float(m[3])))
            m=re.search(r'^\[(\d+)ms\].*GC\((\d+)\) User=([.0-9]+)s Sys=([.0-9]+)s',line)
            if m and start_ms<=launch_ms+int(m[1])<=stop_ms:events.append(dict(uptime_ms=int(m[1]),gc_id=int(m[2]),reported_cpu_s=float(m[3])+float(m[4])))
        metrics['pause_ns']=sum(e.get('pause_ms',0)*1e6 for e in events)
        metrics['gc_event_cpu_ns']=sum(e.get('reported_cpu_s',0)*1e9 for e in events)
        logs.close()
        java=dict(events=events,scope='GC events inside measurement, process launch approximates JVM uptime origin; user + system CPU resolution 10 ms per event, excludes unreported concurrent work.')
    else:java=None
    # Recent V8 exposes allocated bytes between collections in its NVP diagnostics.
    v8=[]
    if lane in ('javascript','node-http'):
        for name in ('server-0.log','runtime.log'):
            p=path/name
            if not p.exists():continue
            for line in p.open(errors='replace'):
                if 'pause=' not in line or 'gc=' not in line:continue
                d=dict(re.findall(r'\b(pause|allocated|total_size_before|total_size_after|gc)=([^ ]+)',line))
                m=re.search(r'\]\s*(\d+) ms:',line)
                if m and 'pause' in d and start_ms<=launch_ms+int(m[1])<=stop_ms:v8.append(d|dict(uptime_ms=int(m[1])))
    if v8:
        metrics['observed_gc_events']=len(v8);metrics['reported_gc_pause_ns']=sum(float(e['pause'])*1e6 for e in v8)
        if all('allocated' in e for e in v8):
            metrics['between_gc_allocated_bytes']=sum(int(e['allocated']) for e in v8)
            metrics['between_gc_bytes_per_second']=metrics['between_gc_allocated_bytes']*1000/(stop_ms-start_ms)
    return dict(measurement_start_ms=start_ms,measurement_end_ms=stop_ms,samples=samples,delta=metrics,counter_interval=scope,java_gc=java,v8_events=v8,
                unavailable={k:'Runtime interface does not expose a valid measurement for this interval' for k in ('gc_cpu_ns','allocated_bytes','pause_ns','collections') if k not in metrics})

def native_and_managed_env(lane,env,path,for_http=False):
    e=dict(env,BENCH_GC_LOG=str(path/'gc-0.log'),DOTNET_PROCESSOR_COUNT='1',GOMAXPROCS='1',UV_THREADPOOL_SIZE='1')
    if lane in ('java','java-netty','java-spring'):
        e['JAVA_TOOL_OPTIONS']='-XX:ActiveProcessorCount=1 -Djava.io.tmpdir='+str(AREA/'tmp')+' -Xlog:gc*,safepoint:file='+str(path/'jvm-0.log')+':uptimemillis,level,tags'
    return e

def assemble(seconds,measurements,sub,work_unit):
    hist=collections.Counter();n=0
    for row in seconds:
        h={int(k):v for k,v in row['latency_bins'].items()};hist.update(h);n+=sum(h.values())
        row.update(quantiles(h,sub))
    dt=measurements['elapsed_ns'];rss=measurements['rss_median_kib']
    rate=n*1e9/dt
    return dict(operations=n,work_unit=work_unit,elapsed_ns=dt,operations_per_second=rate,
                throughput_per_mib=rate/(rss/1024),**quantiles(hist,sub))

def collections_case(lane,rec,duration,cpu,env,path,collection='vector'):
    e=native_and_managed_env(lane,env,path);args=rec['run']+[str(duration+3)]
    if collection!='vector':args.append({'map':'2','set':'3'}[collection])
    if lane=='javascript':
        # V8 NVP messages are on stdout, parsed separately below.
        args.insert(1,'--trace-gc-nvp')
    cmd=['taskset','-c',str(cpu),*args]
    with (path/'runtime.log').open('w') as log:
        launch=time.monotonic_ns();proc=subprocess.Popen(cmd,env=e,stdout=subprocess.PIPE,stderr=log,text=True,bufsize=1,cwd=path,preexec_fn=lambda: os.sched_setaffinity(0,{cpu}))
        rows=[];host_samples=[];start=None
        clock_offset=time.time_ns()-time.monotonic_ns()
        stopping=threading.Event();monitor_errors=[]
        def monitor():
            while True:
                try:host_samples.append((time.monotonic_ns(),proc_usage(proc.pid,cpu)))
                except (FileNotFoundError,ProcessLookupError,StopIteration):return
                except ValueError as err:monitor_errors.append(err);return
                if stopping.wait(.10):return
        sampler=threading.Thread(target=monitor);sampler.start()
        try:
            for line in proc.stdout:
                if line.startswith('['):
                    log.write(line);continue
                fields=line.split()
                if len(fields)!=257:raise ValueError('invalid lifecycle row: '+line[:100])
                end,*bins=map(int,fields)
                if any(v<0 for v in bins) or not sum(bins):raise ValueError('invalid histogram')
                now=time.monotonic_ns()
                row=dict(uptime_ns=end,elapsed_ns=end-(rows[-1]['uptime_ns'] if rows else 0),
                         latency_bins={i:v for i,v in enumerate(bins) if v},operations=sum(bins))
                rows.append(row)
                start=min(start,now-end) if start is not None else now-end
            # wait4 supplies inclusive endpoint CPU and resident high water even if /proc is gone.
            _,status,usage=os.wait4(proc.pid,0);proc.returncode=os.waitstatus_to_exitcode(status)
            if proc.returncode or len(rows)!=duration+3:raise ValueError(f'{lane} exited {proc.returncode}, got {len(rows)} intervals')
        finally:
            stopping.set();sampler.join()
            if proc.returncode is None:terminate(proc)
    if monitor_errors:raise monitor_errors[0]
    if not host_samples:raise ValueError("no process observations")
    finish=time.monotonic_ns()
    for row in rows:
        deadline=start+row['uptime_ns']
        ts,s=min(host_samples,key=lambda pair:abs(pair[0]-deadline))
        row.update(usage=s,usage_offset_ms=(ts-deadline)/1e6,unix_ms=(deadline+clock_offset)//1000000)
    warm=rows[:3];series=rows[3:];start_ms=warm[-1]['unix_ms']
    before=warm[-1]['usage'];tick=1e9/os.sysconf('SC_CLK_TCK')
    rss=[r['usage']['rss_kib'] for r in series if 'usage' in r]
    measured=dict(elapsed_ns=series[-1]['uptime_ns']-warm[-1]['uptime_ns'],rss_median_kib=statistics.median(rss))
    result=assemble(series,measured,8,f'one complete 16,384-element {collection} lifecycle')
    # Whole-process and warm-subtracted CPU have explicit endpoints; include natural shutdown.
    total_cpu_ns=(usage.ru_utime+usage.ru_stime)*1e9
    result.update(server_cpu_ns_per_request=(total_cpu_ns-before['cpu_ticks']*tick)/result['operations'],
        rss_peak_kib=usage.ru_maxrss,rss_median_kib=measured['rss_median_kib'],process_lifetime_ns=finish-launch,
        process_cpu_ns=total_cpu_ns,startup_ns=max(0,start-launch),warmup=warm,series=series,process_exit=proc.returncode,
        post_measurement_to_exit_ns=finish-start-rows[-1]['uptime_ns'],gc=gc_trace(lane,path,start_ms,series[-1]['unix_ms'],(launch+clock_offset)//1000000),
        scope='whole vector construction, validation and scope exit per batch; natural GC and native destruction; no forced collection',failures=0)
    return result

def http_case(lane,rec,duration,cpu,client_cpus,proto,env,path):
    rec=dict(rec)
    if lane in ('go-net-http','go-fiber'):
        exe=AREA/'lifecycle'/(lane+'-app');rec.update(run=[str(exe)],executable_sha256=digest(exe))
    elif lane.startswith('java'):rec['run']=[rec['run'][0],'-javaagent:'+str(AREA/'lifecycle/metrics.jar'),*rec['run'][1:]]
    elif lane=='node-http':rec['run']=[rec['run'][0],'--import',str(BENCH/'javascript/metrics.mjs'),*rec['run'][1:]]
    args=SimpleNamespace(duration=duration,warm=3.,sustained=True,client_cpus=client_cpus)
    with servers(lane,rec,proto,[cpu],env,path,True) as (processes,ports,boot):
        r=measure(processes,ports,[cpu],proto,8,8 if proto=='h2' else 1,args,path,env)
        start=r['phase_start_unix_ms'];end=start+r['duration_ns']//1000000
        drained=proc_usage(processes[0].pid,cpu);time.sleep(1);idle=proc_usage(processes[0].pid,cpu)
    rows=r.pop('seconds');base=assemble(rows,dict(elapsed_ns=r['duration_ns'],rss_median_kib=r['rss_median_kib']),32,'validated HTTP response')
    return r|base|dict(rss_after_disconnect_kib=drained["rss_kib"],rss_after_one_second_idle_kib=idle["rss_kib"],series=rows,protocol=proto,connections=8,streams=8 if proto=='h2' else 1,startup=boot,
        gc=gc_trace(lane,path,start,end,boot['launch_unix_ms']),measured_executable_sha256=rec['executable_sha256'])

def main():
    from common import active
    ap=argparse.ArgumentParser(description=__doc__);ap.add_argument('--track',choices=('collection','http'),required=True)
    ap.add_argument('--protocol',choices=('auto','http1','h2'),default='auto')
    ap.add_argument('--collection',choices=('vector','map','set'),default='vector')
    ap.add_argument('--lanes');ap.add_argument('--durations',type=cpu_list,default=[30,60,300]);ap.add_argument('--cpu',type=int,default=0)
    ap.add_argument('--client-cpus',type=cpu_list,default=[8,10,12,13]);ap.add_argument('--name',required=True)
    ap.add_argument('--preflight',action='store_true');args=ap.parse_args()
    area=AREA/args.name;area.mkdir(exist_ok=True)
    lanes=json.loads(((AREA/'lifecycle/apps.json') if args.track=='collection' else (AREA/'servers.json')).read_text())
    # The synchronous TCP controls cannot service eight persistent connections.
    if args.track=='http':lanes={k:v for k,v in lanes.items() if k not in ('cpp-posix','rust-tcp')}
    if args.lanes:lanes={k:lanes[k] for k in args.lanes.split(',')}
    unavailable={}
    for k,v in list(lanes.items()):
        if v.get('status')!='built' or (args.track=='http' and args.protocol!='auto' and args.protocol not in v['protocols']):
            unavailable[k]=v.get('reason','Protocol unsupported by adapter')
            del lanes[k]
    ids=[args.cpu,*args.client_cpus];top=topology(ids)
    if len({(v['physical_package_id'],v['core_id']) for v in top.values()})!=len(ids) or set(ids)-os.sched_getaffinity(0):ap.error('CPU sets overlap or are unavailable')
    report=dict(kind='runtime-efficiency',schema=1,utc=datetime.now(timezone.utc).isoformat(),host=host(),lanes=lanes,settings=vars(args)|dict(topology=top,resources=envelope(ids),observer_sources={str(p.relative_to(ROOT)):digest(p) for p in (BENCH/'harness/runtime_efficiency.py',BENCH/'harness/http_portfolio.py',BENCH/'harness/http/RuntimeStats.java',BENCH/'harness/http/RuntimeStats.cs',BENCH/'harness/http/runtime_stats.go.in',BENCH/'javascript/metrics.mjs')},clk_tck=os.sysconf("SC_CLK_TCK"),observer_period_seconds=1,allowed_affinity=sorted(os.sched_getaffinity(0)),load_sha256=digest(DEPS/"load") if args.track=="http" else None),rows=[],errors=[],unsupported=unavailable)
    identity_file=area/'measurement-inputs.json'
    identity=json.dumps(dict(settings=report['settings'],host=report['host'],lanes=lanes),sort_keys=True)
    if identity_file.exists() and identity_file.read_text()!=identity:raise ValueError('run directory contains different inputs, choose a new name')
    if not identity_file.exists() and list(area.glob('*/measurement.json')):raise ValueError('unfingerprinted measurements in output directory')
    identity_file.write_text(identity)
    tasks=[(k,d) for d in args.durations for k in lanes];random.Random(941).shuffle(tasks)
    env=environment()
    for k,d in tasks:
        active(f'{k} {args.track} {d}s window')
        path=area/(k+'-'+str(d));path.mkdir(exist_ok=True);saved=path/'measurement.json'
        try:
            if saved.exists():row=json.loads(saved.read_text())
            else:
                if args.track=='collection':r=collections_case(k,lanes[k],d,args.cpu,env,path,args.collection)
                else:r=http_case(k,lanes[k],d,args.cpu,args.client_cpus,args.protocol if args.protocol!='auto' else ('h2' if k in ('c-h2o','clyth-h2o') else 'http1'),env,path)
                if d>=3 and k in ('go','java','javascript','csharp','csharp-aot','go-net-http','go-fiber','java-netty','java-spring','node-http','kestrel','kestrel-native-aot'):
                    if not r['gc']['counter_interval']:
                        raise ValueError('managed observer did not supply two in-window samples')
                if args.track=='collection':
                    r['rss_verified']=all(s['usage']['rss_method']=='smaps_rollup' for s in r['series'])
                row=r|dict(lane=k,duration=d,track=args.track,block=0)
                atomic_json(saved,row)
                import gzip,shutil
                for logfile in path.glob('*.log'):
                    if logfile.stat().st_size>=100_000:
                        with logfile.open('rb') as src,gzip.open(str(logfile)+'.gz','wb',compresslevel=3) as dst:shutil.copyfileobj(src,dst)
                        logfile.unlink()
            report['rows'].append(row);print('validated',args.track,k,d,round(row['operations_per_second']),flush=True)
        except (ValueError,OSError,RuntimeError,subprocess.SubprocessError) as exc:
            print('failed',k,d,str(exc),flush=True);report['errors'].append(dict(lane=k,duration=d,reason=str(exc)))
        atomic_json(area/'partial.json',report)
    if report['errors']:raise SystemExit(1)
    if not args.preflight:save_raw(report)
if __name__=='__main__':main()
