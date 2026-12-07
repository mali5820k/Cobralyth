# SPDX-FileCopyrightText: 2022 Muhammad H. Ali (mali5820k)
# SPDX-License-Identifier: MIT
"""Versioned application summaries and compact, independently fetchable time series."""
from collections import defaultdict
import gzip,json,statistics
from common import encode
from analyze import identifier,lane_info,summary

CONCURRENT={
    'requests_per_second':('req/s','post-warmup'), 'p50_us':('us','post-warmup'), 'p95_us':('us','post-warmup'),
    'p99_us':('us','post-warmup'),'p999_us':('us','post-warmup'),'p9999_us':('us','post-warmup'),
    'server_cpu_ns_per_request':('ns/request','post-warmup'),'client_cpu_ns_per_request':('ns/request','post-warmup'),
    'rss_peak_kib':('KiB','post-warmup'),'rss_median_kib':('KiB','post-warmup'),'throughput_per_mib':('req/s/MiB','post-warmup'),
    'failures':('requests','post-warmup'),'warmup_rate':('req/s','warmup'),'listener_ready_ms':('ms','startup')}
def dimensions(d,r):
    h=r.get('track','http')=='http'
    if h:
        p=r['protocol'];w=r.get('workers',1);c=r['connections'];streams=r['streams']
        return dict(protocol='HTTP/2' if p=='h2' else 'HTTP/1.1',framework_protocol=p,handler='inline',tls=False,
                    workers=w,connections=c,streams_per_connection=streams,concurrency=c*streams,
                    worker_model='independent-process-replicas',server_cpus=d['settings'].get('server_cpus',[d['settings'].get('cpu',0)])[:w],
                    load_cpus=d['settings']['client_cpus'],payload_bytes=13)
    return dict(workers=1,elements_per_operation=16384,server_cpus=[d['settings']['cpu']],worker_model='single-application-process')
def lane_desc(d,r):
    k=r['lane'];info=d['lanes'][k];info=dict(info)
    if r.get('measured_executable_sha256'):info['executable_sha256']=r['measured_executable_sha256']
    return lane_info(d,info['language'],k,info)
def analyze_app(d,raw):
    coverage_ok=False;rows=[];machine=identifier(d['host']);key=raw.split('/')[-1].split('.')[0]
    if d['kind']=='http-concurrent':
        buckets=defaultdict(dict);meta={};observed=defaultdict(set)
        settings=d['settings']
        expected={(lane,proto,w,c) for lane,info in d['lanes'].items() if info['status']=='built'
                  for proto in settings['protocols'].split(',') if proto in info['protocols']
                  for w in settings['workers'] for c in ([w] if settings.get('one_load') and lane in ('cpp-posix','rust-tcp') else settings['connections'])
                  if lane not in ('cpp-posix','rust-tcp') or c<=w}
        for r in d['rows']:
            cell=(r['lane'],r['protocol'],r['workers'],r['connections'])
            if r['block'] in observed[cell]:raise ValueError('duplicate trial cell/block')
            if r['failures'] or r['requests']<=0 or r['total_dials']!=r['connections']:raise ValueError('invalid HTTP measurement')
            observed[cell].add(r['block'])
            dim=dimensions(d,r); lane=lane_desc(d,r);values=dict(r)
            values['warmup_rate']=r['warmup']['requests']*1e9/r['warmup']['duration_ns']
            values['listener_ready_ms']=r['startup']['listener_ready_ns']/1e6
            for metric,(unit,phase) in CONCURRENT.items():
                if r.get('rss_verified') is False and metric in ('throughput_per_mib','rss_median_kib','rss_peak_kib'):continue
                if metric not in values or (metric=='p999_us' and r['requests']<10000):continue
                sem='Loopback plaintext GET /; 13 verified bytes; persistent connections; closed loop; no retries or pipelining in HTTP/1.1.'
                dims=dict(dim)
                if phase=='startup':dims.update(connections=0,concurrency=0,streams_per_connection=0)
                group=identifier([machine,'concurrent-http-v1',dims,metric,phase,d['settings']['warm'],d['settings']['duration'],d['settings']['load_sha256']])
                ix=(group,r['lane']); buckets[ix][r['block']]=values[metric]
                meta[ix]=dict(workload=f"http.{r['protocol']}.inline.concurrent_{metric}",category='http',operation=metric,size=dims['concurrency'],element_type='13-byte-ascii',
                    semantics=sem,phase=phase,track='concurrent-http',unit=unit,comparison_group=group,machine=machine,raw=raw,
                    configuration=dims,framework=d['lanes'][r['lane']]['framework'],**lane)
        coverage_ok=expected==set(observed) and all(v==set(range(settings['samples'])) for v in observed.values())
        for ix,v in buckets.items():
            row=meta[ix];ok=len(v)==d['settings']['samples'];rows.append(row|dict(statistics=summary(list(v.values())),observations=len(v),status='validated' if ok else 'incomplete'))
    qualified=not d.get('partial') and coverage_ok and d['kind']=='http-concurrent' and d['settings']['samples']>=6 and bool(rows) and not d['errors']
    return dict(schema_version=1,run=key,measured_at=d['utc'],qualification='qualified' if qualified else 'descriptive' if d['kind']=='runtime-efficiency' else 'exploratory',
        environment=d['host'],settings=d['settings'],records=rows,availability={k:{a:v[a] for a in ('framework','status','protocols','reason') if a in v} for k,v in d['lanes'].items()})
def clean_sample(s):
    return {k:v for k,v in s.items() if k not in ('pid','thread_masks')}
def gc_rates(samples):
    intervals=[]
    for a,b in zip(samples,samples[1:]):
        dt=(b['unix_ms']-a['unix_ms'])/1000
        if dt<=0:continue
        rates=dict(end_unix_ms=b['unix_ms'],elapsed_seconds=dt)
        for field in ('allocated_bytes','allocations','frees','collections','pause_ns','gc_cpu_ns'):
            if a.get(field) is None or b.get(field) is None or b[field]<a[field]:continue
            rates[field+'_per_second']=(b[field]-a[field])/dt
        intervals.append(rates)
    return intervals

def stability(series):
    points=[s for s in series if s.get('operations_per_second',0)>0 and s.get('p99_us',0)>0]
    width=len(points)//8
    if width<2:return dict(verified=False,reason='fewer than 16 complete seconds')
    tail=points[-4*width:]
    rate=[];p99=[]
    for start in range(0,len(tail),width):
        window=tail[start:start+width]
        rate.append(statistics.median(p['operations_per_second'] for p in window))
        p99.append(statistics.median(p['p99_us'] for p in window))
    return dict(verified=max(rate)<=min(rate)*1.05 and max(p99)<=min(p99)*1.10,
                window_seconds=width,rate_windows=rate,p99_windows_us=p99,
                rule='Last four window medians including holdout; 5% throughput and 10% p99 tolerances. Timing observation only.')
def assets(d,results,key,write):
    inventory={}
    for k,v in d['lanes'].items():
        inventory[k]={a:v[a] for a in ('framework','implementation','language','version','runtime_version','flags','commands','executable_sha256','tool_sha256','source_sha256','protocols','release','libraries','dependency_sha256','run') if a in v}
    root='applications/v1/'+key
    overview=dict(schema_version=1,id=key,kind=d['kind'],measured_at=d['utc'],environment=d['host'],settings=d['settings'],servers=inventory,unsupported=d.get('unsupported',{}),errors=d.get('errors',[]),cells=[])
    if d['kind']=='runtime-efficiency':
        lifetimes=[]
        for r in d['rows']:
            dim=dimensions(d,r);series=[];gc=r['gc']
            for interval in r['series']:
                # Diagnostics retain exact histogram buckets in raw. Website fetches compact quantile/time series on demand.
                count=interval.get('operations',interval.get('requests',0))
                row={k:v for k,v in interval.items() if k not in ('latency_bins','usage')}
                row['operations']=count
                if 'second' in row and gc.get('measurement_start_ms') is not None:row['start_unix_ms']=gc['measurement_start_ms']+1000*row['second']
                if 'usage' in interval:row.update(clean_sample(interval['usage']))
                if 'elapsed_ns' in interval:row['operations_per_second']=count*1e9/interval['elapsed_ns']
                elif interval['second']<r['duration']:row['operations_per_second']=count
                series.append(row)
            if r['track']=='collection':
                warm=r['warmup'][-1];prev=warm['usage']['cpu_ticks']
                for sec in series:
                    ticks=sec['cpu_ticks'];n=sec['operations']
                    if n:sec['cpu_ns_per_operation']=(ticks-prev)*1e9/d['settings']['clk_tck']/n if 'clk_tck' in d['settings'] else None
                    sec['throughput_per_mib']=sec['operations_per_second']/(sec['rss_kib']/1024);prev=ticks
            else:
                for i,sec in enumerate(series):
                    if not sec['operations'] or 'operations_per_second' not in sec:continue
                    t=i*1_000_000_000;samples=r['samples']
                    at=min(samples,key=lambda pair:abs(pair[0]-t));end=min(samples,key=lambda pair:abs(pair[0]-(t+1_000_000_000)))
                    cpu=lambda s:sum(p['cpu_ticks'] for p in s[1])
                    hz=d['settings'].get('clk_tck')
                    if hz:sec['cpu_ns_per_operation']=(cpu(end)-cpu(at))*1e9/hz/sec['operations']
                    sec['rss_kib']=sum(p['rss_kib'] for p in end[1]);sec['throughput_per_mib']=sec['operations_per_second']/(sec['rss_kib']/1024)
            if r['track']=='collection':
                warm=[dict(elapsed_ns=s['elapsed_ns'],operations=s['operations'],rss_kib=s['usage']['rss_kib']) for s in r['warmup']]
            else:
                warm=[dict(elapsed_ns=r['warmup']['duration_ns'],operations=r['warmup']['requests'],failures=r['warmup']['failures'])]
            timeline=dict(schema_version=1,units={'latency':'microseconds, histogram bucket upper edge','rss':'KiB','rate':'completed operations/second'},series=series,warmup=warm,
                          gc_samples=gc['samples'],gc_rates=gc_rates(gc['samples']),gc_event_clock=gc['java_gc']['scope'] if gc['java_gc'] else None,
                          java_gc_events=gc['java_gc']['events'] if gc['java_gc'] else [],v8_gc_events=gc['v8_events'])
            file=f"{root}/{r['lane']}-{r['duration']}s.json.gz";write(results/file,gzip.compress(encode(timeline),mtime=0),True)
            metrics={k:r[k] for k in ('work_unit','operations','elapsed_ns','operations_per_second','throughput_per_mib','p50_us','p95_us','p99_us','p999_us','p9999_us',
                'rss_median_kib','rss_peak_kib','rss_after_disconnect_kib','rss_after_one_second_idle_kib','failures','process_exit','process_cpu_ns','process_lifetime_ns','post_measurement_to_exit_ns','startup_ns','verified_plateau','client_busy_fraction','rss_verified') if k in r}
            if r.get('rss_verified') is False:
                metrics.pop('throughput_per_mib',None)
                metrics['rss_qualification']='status-only, process rollup unavailable'
            metrics['cpu_ns_per_operation']=r['server_cpu_ns_per_request']
            gc_totals=gc['delta']
            if gc['java_gc']:
                events=[e['pause_ms'] for e in gc['java_gc']['events'] if 'pause_ms' in e]
                if events:gc_totals=gc_totals|dict(mean_pause_ns=statistics.mean(events)*1e6)
            elif gc['counter_interval'] and gc_totals.get('collections') and 'pause_ns' in gc_totals:
                gc_totals=gc_totals|dict(mean_pause_ns=gc_totals['pause_ns']/gc_totals['collections'])
            if r['track']=='http':
                metrics['startup_ns']=r['startup']['listener_ready_ns']
                metrics['process_exits']=r['startup']['exits']
                metrics['rss_lifetime_peak_kib']=max(e['ru_maxrss_kib'] for e in r['startup']['exits'])
                metrics['process_cpu_ns']=sum(e['cpu_ns'] for e in r['startup']['exits'])
                metrics['process_lifetime_ns']=max(e['full_lifetime_ns'] for e in r['startup']['exits'])
                warm_count=r['connections']+r['warmup']['requests']
            else:
                warm_count=sum(s['operations'] for s in r['warmup'])
            whole_operations=r['operations']+warm_count
            lifetimes.append(dict(lane=r['lane'],seconds=r['duration'],whole_operations=whole_operations,
                process_cpu_ns=metrics['process_cpu_ns'],process_lifetime_ns=metrics['process_lifetime_ns'],
                cpu_ns_per_operation=metrics['process_cpu_ns']/whole_operations))
            # Logged pause events use runtime-relative clocks. Supply their corresponding
            # process origin so event overlays use the same axis as the one-Hz counters.
            if gc['java_gc'] or gc['v8_events']:
                if r['track']=='http': origin=r['startup']['launch_unix_ms']
                else: origin=round(r['warmup'][0]['unix_ms']-(r['warmup'][0]['uptime_ns']+r['startup_ns'])/1e6)
                metrics['gc_process_origin_unix_ms']=origin
            overview['cells'].append(dict(lane=r['lane'],language=d['lanes'][r['lane']]['language'],framework=d['lanes'][r['lane']].get('framework'),track=r['track'],seconds=r['duration'],
                configuration=dim,metrics=metrics,gc=gc_totals,gc_counter_interval=gc['counter_interval'],gc_applicable=r['lane'] in ('go','java','csharp','csharp-aot','javascript','go-net-http','go-fiber','java-netty','java-spring','kestrel','kestrel-native-aot','node-http'),
                measured_stability=stability(series),unavailable=gc['unavailable'],series=file,
                executable_sha256=r.get('measured_executable_sha256',d['lanes'][r['lane']]['executable_sha256']),independent_runs=1))
        write(results/(root+'/lifetimes.json'),encode(dict(schema_version=1,cells=lifetimes,
            scope='Process launch through observed exit. Denominator includes measurement, warmup and HTTP connection priming.')),True)
    else:
        buckets=defaultdict(list)
        for r in d['rows']:buckets[r['lane'],r['protocol'],r['workers'],r['connections']].append(r)
        for (k,p,w,c),rs in sorted(buckets.items()):
            metrics={m:summary([r[m] for r in rs]) for m in CONCURRENT if all(m in r for r in rs) and (m!='p999_us' or all(r['requests']>=10000 for r in rs))}
            overview['cells'].append(dict(lane=k,configuration=dimensions(d,rs[0]),metrics=metrics,plateaus=sum(r['verified_plateau'] for r in rs),
                measured_blocks=len(rs),worst_worker_rss_kib=max(max(r['worker_high_water_kib']) for r in rs),failures=sum(r['failures'] for r in rs)))
    file=root+'/index.json';write(results/file,encode(overview),True)
    return dict(run=key,kind=d['kind'],file=file,cells=len(overview['cells']),measured_at=d['utc'])

def render_portfolio(results,refs,write):
    summaries=[json.loads((results/ref['file']).read_text()) for ref in refs]
    concurrent={};eff={}
    for run in sorted(summaries,key=lambda data:data['measured_at']):
        if run['kind']=='http-concurrent':
            for cell in run['cells']:
                cfg=cell['configuration']
                if cell['measured_blocks']>=6 and not cell['failures']:
                    concurrent[(cfg['protocol'],cell['lane'],cfg['workers'],cfg['connections'])]=cell
        else:
            for c in run['cells']:eff[c['track'],(c['lane'],c['configuration'].get('protocol','')),c['seconds']]=c
    lines=['# Concurrent HTTP and sustained lifecycle measurements','',
        'The concurrent sweep uses closed-loop traffic with validated response bodies and six interleaved blocks. Throughput is the median of the block rates. Latency is the median of the block percentiles. The four-worker service has four ports and independent process heaps. [Workloads, affinity, versions and reproduction](../HTTP-APPLICATIONS.md) · [Chart and time-series index](applications/index.json)','']
    for proto in ('HTTP/1.1','HTTP/2'):
        lines+=['## '+proto+' application throughput','',
            'The table fixes the connection count at 32. HTTP/1.1 has one outstanding request per connection. HTTP/2 permits eight streams per connection. The complete curves include lower and higher concurrency. The operating point that maximizes request rate may have substantially higher tail latency.','',
            '| Implementation | 1 worker req/s | 4 workers req/s | 4 / 1 | 4 workers p99 µs | 4 workers p99.9 µs | 4 workers CPU ns/request | 4 workers sampled peak MiB |',
            '|---|---:|---:|---:|---:|---:|---:|---:|']
        for k in sorted({i[1] for i in concurrent if i[0]==proto}):
            a=concurrent.get((proto,k,1,32));b=concurrent.get((proto,k,4,32))
            if not (a and b):continue
            am,bm=a['metrics'],b['metrics']
            med=lambda key:bm[key]['median']
            tail=f"{med('p999_us'):,.1f}" if 'p999_us' in bm else '—'
            lines.append(f"| {k} | {am['requests_per_second']['median']:,.0f} | {med('requests_per_second'):,.0f} | {med('requests_per_second')/am['requests_per_second']['median']:.2f}× | {med('p99_us'):,.1f} | {tail} | {med('server_cpu_ns_per_request'):,.0f} | {med('rss_peak_kib')/1024:.1f} |")
        lines+=['']
    if concurrent:
        lines+=['The POSIX and Rust synchronous controls have one accepted connection per replica. Their supported cells appear in the machine-readable sweep. Peak rates require checking client CPU, connection count and latency together. The historical sequential HTTP/1.1 and single-connection H2O records retain their original identities.','']
        a=concurrent.get(('HTTP/2','clyth-h2o',4,32))
        if a and 'client_cpu_ns_per_request' in a['metrics']:
            m=a['metrics'];approx=m['requests_per_second']['median']*m['client_cpu_ns_per_request']['median']/1e9
            lines+=[f"The four-worker Clyth H2O cell used approximately {approx:.1f} load-generator CPU equivalents out of four (product of medians). {a['plateaus']} of {a['measured_blocks']} blocks met the four-window throughput criterion. This measures the complete client/server path at that operating point. It does not establish the server's standalone capacity.",'']
    for track in ('collection','http'):
        subset={i:c for i,c in eff.items() if i[0]==track}
        if not subset:continue
        lines+=['## '+('Sustained collection lifecycle' if track=='collection' else 'Sustained HTTP services'),'',
            'Rates use completed vector lifecycles or validated HTTP responses. Each duration is a separate fresh process. Memory, CPU and tail latency in the table are from the longest recorded exposure for that row. Each exposure supplies one trial. [Per-second measurements, GC counters and available event data](applications/index.json)','',
            '| Lane | 30 s ops/s | 60 s ops/s | 300 s ops/s | CPU ns/op | Median MiB | Ops/s/MiB | p99.99 µs |','|---|---:|---:|---:|---:|---:|---:|---:|']
        for lane in sorted({i[1] for i in subset}):
            rows={i[2]:c for i,c in subset.items() if i[1]==lane}
            rates=[f"{rows[t]['metrics']['operations_per_second']:,.0f}" if t in rows else '—' for t in (30,60,300)]
            m=rows[max(rows)]['metrics'];tail=f"{m['p9999_us']:,.1f}" if 'p9999_us' in m else '—'
            efficiency=f"{m['throughput_per_mib']:,.1f}" if m.get('throughput_per_mib') is not None else '—'
            proto=' ('+rows[max(rows)]['configuration']['protocol']+')' if track=='http' else ''
            lines.append('| '+lane[0]+proto+' | '+' | '.join(rates)+f" | {m['cpu_ns_per_operation']:,.0f} | {m['rss_median_kib']/1024:.1f} | {efficiency} | {tail} |")
        lines+=['']
        managed=[c for (t,k,s),c in subset.items() if c['gc_applicable'] and s==max(dur for tt,lane,dur in subset if lane==k)]
        if managed:
            lines+=['GC and allocation observations for the longest run of each managed lane. Allocation is MiB per second. Pause and GC CPU are milliseconds per measured second. Go provides a runtime estimate of GC CPU that can overestimate actual CPU. Java reports CPU for logged GC events at 10 ms resolution. V8 allocation is counted between observed collections. An empty cell means the runtime observer supplied no comparable counter.','',
                    '| Lane | Exposure | Collections/s | Pause ms/s | GC CPU ms/s | Allocated MiB/s |','|---|---:|---:|---:|---:|---:|']
            for c in sorted(managed,key=lambda cell:cell['lane']):
                g=c['gc'];period=c.get('gc_counter_interval') or {}
                dt=period.get('seconds');java=c['lane'] in ('java','java-spring','java-netty')
                fmt=lambda x:'—' if x is None else f'{x:,.2f}'
                p=None if 'pause_ns' not in g else g['pause_ns']/1e6/(c['seconds'] if java else dt or c['seconds'])
                cpu=(g['gc_cpu_ns']/1e6/dt if 'gc_cpu_ns' in g and dt else
                     g['gc_event_cpu_ns']/1e6/c['seconds'] if 'gc_event_cpu_ns' in g else None)
                alloc=g.get('allocated_bytes_per_second',g.get('between_gc_bytes_per_second'))
                lines.append('| '+' | '.join([c['lane']+(' ('+c['configuration']['protocol']+')' if track=='http' and sum(m['lane']==c['lane'] for m in managed)>1 else ''),str(c['seconds'])+' s',fmt(g.get('collections_per_second')),fmt(p),fmt(cpu),fmt(alloc/1048576 if alloc is not None else None)])+' |')
            lines+=['']
    write(results/'HTTP-APPLICATIONS.md',('\n'.join(lines)+'\n').encode())
