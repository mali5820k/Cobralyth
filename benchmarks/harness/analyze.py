# SPDX-FileCopyrightText: 2022 Muhammad H. Ali (mali5820k)
# SPDX-License-Identifier: MIT
"""Block-level summaries. Repetitions in a single JIT process are one observation."""
from collections import defaultdict
import hashlib
import math
import statistics as st
from common import encode


def quantile(values,p):
    ordered=sorted(values); x=(len(ordered)-1)*p; i=int(x)
    return ordered[i]+(ordered[min(i+1,len(ordered)-1)]-ordered[i])*(x-i)


def summary(values):
    # Deterministic order-statistic interval for the population median, iid continuous blocks.
    n=len(values);vals=sorted(values);mid=st.median(vals);mean=st.mean(vals);sd=st.stdev(vals) if n>1 else None
    k=0
    while k<n//2 and 2*sum(math.comb(n,i) for i in range(k+1))/2**n<=.05:k+=1
    return dict(n=n,median=mid,min=vals[0],max=vals[-1],stdev=sd,
                cv=(sd/abs(mean) if sd is not None and mean else None),iqr=quantile(vals,.75)-quantile(vals,.25),
                median_ci95=[vals[k-1],vals[n-k]] if k else None)


def lane_info(raw,lang,implementation,info):
    return dict(language=lang,implementation=implementation,version=info.get('version'),flags=info.get('flags',info.get('commands')),
                release=info.get('release'),frontend_sha256=info.get('frontend_sha256'),
                executable_sha256=info.get('executable_sha256'),sources=info.get('source_sha256',{}))


def observations(d):
    kind=d['kind']
    if kind=='idiomatic':
        cases={c['id']:c for c in d['cases']}
        for r in d.get('startup',[]):
            name=r['language'];info=d['lanes'][name]
            if info['status']=='built':
                yield ('jit.process_startup',0,'process','Fresh process, parse configuration and exit with zero kernel invocations.',
                       'fresh-process','idiomatic','ns/process',lane_info(d,info.get('language',name),info.get('implementation',name+'-stdlib'),info),r['block'],r['ns'])
        verified={(r['case'],r['size'],r['language']) for r in d.get('steady_checks',[]) if r['verified']}
        for r in d['rows']:
            if r['phase']=='warming' and (d.get('jit_phases_version',1)<2 or r['language'] not in ('java','javascript','csharp')):continue
            name=r['language']; c=cases[r['case']]; info=d['lanes'][name]
            if info['status']!='built':continue
            phase='cold-first-kernel' if r['phase'] in ('cold','cold-measured') else 'warm-kernel'
            if r['phase']=='warming': phase='jit-warmup'
            yield (c['id'],r['size'],c['type'],c['semantics'],phase,'idiomatic','ns/op',
                   lane_info(d,info.get('language',name),info.get('implementation',name+'-stdlib'),info),r['block'],r['ns']/r['operations'])
            if (c['id'],r['size'],name) in verified and r['iteration'] >= d['settings']['warmups']+d['settings']['iterations']-d['settings']['steady_window']:
                yield (c['id'],r['size'],c['type'],c['semantics'],'verified-timing-plateau','idiomatic','ns/op',
                       lane_info(d,info.get('language',name),info.get('implementation',name+'-stdlib'),info),r['block'],r['ns']/r['operations'])
    elif kind=='jit-verification':
        cases={c['id']:c for c in d['cases']}
        verified={(r['case'],r['size'],r['language']) for r in d['steady_checks'] if r['verified']}
        for b in d['blocks']:
            lang=b['language'];case=cases[b['case']];info=d['lanes'][lang]
            if (b['case'],b['size'],lang) not in verified:continue
            desc=lane_info(d,lang,info.get('implementation',lang+'-stdlib'),info)
            for ns in b['ns'][-b['width']:]:
                yield (b['case'],b['size'],case['type'],case['semantics'],'verified-timing-plateau',
                       'idiomatic','ns/op',desc,b['block'],ns/b['operations'])
    elif kind=='provider-comparison':
        for r in d['rows']:
            if r.get('warmup'):continue
            c=d['cases'][r['case']]
            info=d['lanes'][r['lane']]
            yield (c['id'],r['size'],c['type'],c['semantics'],c['phase'],
                   d['track'],c['unit'],lane_info(d,info['language'],info['implementation'],info),
                   r['block'],r['ns']/r['ops'])
    elif kind in ('h2','http1'):
        h2=kind=='h2'
        rows=d['report']['rows'] if h2 else d['rows']
        for r in rows:
            lane=r['lane']
            if h2:
                exe=d['report']['binaries'][lane];info=d.get('lane_provenance',{}).get(lane,d['provenance'][exe])
                desc=lane_info(d,info['language'],info['implementation'],info|dict(executable_sha256=exe))
            else:desc=lane_info(d,d['lanes'][lane]['language'],lane,d['lanes'][lane])
            params=d['report']['settings'] if h2 else d['settings']
            handler='file' if h2 and lane=='C H2O' else 'inline'
            for metric,unit in [('requests_per_second','req/s'),('p99_us','us'),('server_cpu_ns_per_request','ns/request'),('peak_rss_kib','KiB')]:
                if r.get(metric) is None:continue
                yield (f'http.{kind}.{handler}.{metric}',params['requests'],'13-byte-ascii',
                       f'plaintext GET /, {handler} handler, single persistent connection, '+('16 multiplexed streams' if h2 else 'one outstanding request'),
                       'warm-server','matched-wire',unit,desc,r['trial' if h2 else 'block'],r[metric])
            if not h2 and 'startup_ns' in r:
                startup='Fresh server process to first validated response; readiness is polled every 25 ms.'
                yield ('http.http1.inline.startup',1,'13-byte-ascii',startup,'fresh-process','matched-wire','ns/process',desc,r['block'],r['startup_ns'])
                for batch in r['warmup_blocks']:
                    yield ('http.http1.inline.warmup',params['warmup'],'13-byte-ascii','Validated requests on one persistent warmup connection.',
                           'warming-server','matched-wire','ns/request',desc,r['block'],batch['ns']/batch['count'])
                flags=[x['verified_latency_plateau'] for x in rows if x['lane']==lane]
                if len(flags)==params['samples'] and all(flags):
                    yield ('http.http1.inline.latency',params['requests'],'13-byte-ascii','Median latency in the fourth request window after three stable windows.',
                           'verified-timing-plateau','matched-wire','ns/request',desc,r['block'],r['steady_windows_ns'][-1])
    elif kind=='campaign':
        for group,g in d['groups'].items():
            hashes={s.split('/')[-1]:h for s,h in (g.get('hashes') or g['sha256']).items()}
            def lane(program,exe=None):
                isc=program=='clyth'
                return dict(language='clyth' if isc else 'c',implementation='clyth-native' if isc else 'native-'+program,
                    version='Zig '+d['groups']['collections']['zig'],flags=d['groups']['collections']['flags'],
                    release=d['manifest']['compiler'].split('/')[-3] if isc else None,frontend_sha256=hashes['frontend'] if isc else None,
                    executable_sha256=hashes[exe or program],sources={k:v for k,v in hashes.items() if k.endswith(('.c','.h','.clyth')) and (k.endswith('.clyth') if isc else not k.endswith('.clyth'))})
            if group=='kernels':
                for family,rec in g['groups'].items():
                    for label,values in rec['samples_ns_op'].items():
                        for i,value in enumerate(values):
                            yield ('kernel.'+family+'.'+rec['operation'],rec['operations'],{'primitives':'i64','strings':'ascii','hashing':'i64','file-io':'bytes'}[family],
                                   rec['operation'],'warm-kernel','matched-kernel','ns/op',lane(label,'io-kernel' if family=='file-io' else label),i,value)
                continue
            for r in g['measurements']:
                name=r['phase'];cat=name.split('.')[0];size=r.get('size')
                if size is None:
                    if group=='lookup':size=16384
                    elif cat.startswith('record_'):size=2048
                    elif name in ('array.string_index','vector.string_index'):size=1
                    elif cat=='string':size=16384
                    else:size=16384
                element=('managed-record' if group in ('records','large-records') or cat.startswith('record_') else
                         'string' if cat.startswith('text') or 'string' in name else 'i64')
                semantics='Validated native '+group+' case '+name
                if name in ('record_map.get_copy','map_get_copy') and d['manifest'].get('control_policy')=='natural-native-v1':
                    semantics+='; independent value and cleanup with ordinary optimizer freedom'
                yield (group+'.'+name,size,element,semantics,'warm-kernel',
                       ('record-layout' if group in ('records','large-records') else 'matched-'+group),'ns/op',lane(r['program']),r.get('pair',r.get('round')),r['ns']/r['operations'])


def identifier(value):
    return hashlib.sha256(encode(value)).hexdigest()


def analyze(d,raw_ref):
    if d['kind'] in ('http-concurrent','runtime-efficiency'):
        from application_results import analyze_app
        return analyze_app(d,raw_ref)
    buckets={};machine=identifier(d['host'])
    if d['kind']=='idiomatic':
        a=d['settings'];settings={k:a[k] for k in ('cpu','seed','warmups','iterations')}
        if a.get('steady_window'):
            settings['steady_window']=a['steady_window']
    elif d['kind'] in ('provider-comparison','jit-verification'):settings=d['settings']
    elif d['kind']=='http1':settings={k:v for k,v in d['settings'].items() if k not in ('lanes','samples')}
    elif d['kind']=='h2':settings={k:v for k,v in d['report']['settings'].items() if k in ('server_cpu','client_cpu','warmup','requests')}
    else:settings={'cpu_by_group':{k:g['cpu'] for k,g in d['groups'].items()},'warmup_per_lane':1}
    for case,size,element,sem,phase,track,unit,lane,block,value in observations(d):
        group=identifier([machine,settings,case,size,element,sem,phase,track,unit])
        key=(group,identifier(lane))
        if key not in buckets:
            buckets[key]=({'workload':case,'category':case.split('.')[1 if case.startswith(('collections.','kernel.','lookup.')) else 0],
                'operation':case.split('.')[-1],'size':size,'element_type':element,'semantics':sem,'phase':phase,'track':track,'unit':unit,
                'comparison_group':group,'machine':machine,'raw':raw_ref,'status':'validated',**lane},defaultdict(list))
        buckets[key][1][block].append(value)
    rows=[];controls={}
    for (grp,_),(row,byblock) in buckets.items():
        if row['implementation'] in ('c-stdlib','native-cc','native-cc-inline','h2o-c-inline','stc-cstr-counted','cc-native-doubly-linked'):
            controls[grp]=(row['implementation'],{b:st.median(v) for b,v in byblock.items()})
    for (grp,_),(row,byblock) in sorted(buckets.items()):
        blocks={b:st.median(v) for b,v in byblock.items()}
        row['statistics']=summary(list(blocks.values()));row['observations']=sum(map(len,byblock.values()))
        ref,control=controls.get(grp,(None,None))
        if control and set(control)==set(blocks) and all(control.values()):
            row['ratio_control']=ref
            row['paired_ratio']=summary([v/control[b] for b,v in blocks.items()])
        if row['unit']=='ns/op' and min(blocks.values())>0:
            row['throughput_ops_s']=summary([1e9/v for v in blocks.values()])
        rows.append(row)
    usable=not d.get('partial') and bool(rows) and all(r['statistics']['n']>=6 for r in rows) and not any(v['status']=='failed' for v in d.get('lanes',{}).values())
    return dict(schema_version=1,qualification='qualified' if usable else 'exploratory',run=raw_ref.split('/')[-1].split('.')[0],measured_at=d['utc'],environment=d['host'],
                settings=settings,records=rows,availability={n:{k:v for k,v in rec.items() if k in ('status','reason')} for n,rec in d.get('lanes',{}).items()})


if __name__=='__main__':
    import argparse,gzip,json
    from pathlib import Path
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('raw',type=Path)
    args=ap.parse_args()
    data=gzip.decompress(args.raw.read_bytes())
    if args.raw.name!=hashlib.sha256(data).hexdigest()+'.json.gz':ap.error('invalid raw receipt hash')
    report=analyze(json.loads(data),'raw/'+args.raw.name)
    print(json.dumps(report,indent=2))
