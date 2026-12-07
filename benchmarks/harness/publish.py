# SPDX-FileCopyrightText: 2022 Muhammad H. Ali (mali5820k)
# SPDX-License-Identifier: MIT
"""Recreate website assets solely from the content-addressed raw measurements."""
import argparse
import csv
import gzip
import hashlib
import json
import os
from pathlib import Path
from common import RESULTS, encode
from analyze import analyze,identifier


def write(path,data,immutable=False):
    path.parent.mkdir(parents=True,exist_ok=True)
    if path.exists():
        if path.read_bytes()==data:return
        if immutable:raise ValueError(f'history changed under immutable identity: {path}')
    pending=path.with_name('.'+path.name+'.'+str(os.getpid()))
    pending.write_bytes(data);pending.replace(path)


def publish(results):
    history=[];latest={};machines={};availability=[];toolchains={};trend=[];applications=[]
    for path in sorted((results/'raw').glob('*.json.gz')):
        contents=gzip.decompress(path.read_bytes());key=hashlib.sha256(contents).hexdigest()
        if path.name!=key+'.json.gz':raise ValueError(f'corrupt raw receipt: {path}')
        raw=json.loads(contents)
        if raw['kind'] in ('http-concurrent','runtime-efficiency'):
            from application_results import assets
            applications.append(assets(raw,results,key,write))
        run=analyze(raw,str(path.relative_to(results)))
        date=run['measured_at'];file='history/v1/'+date[:10]+'-'+key+'.json'
        write(results/file,encode(run),True)
        history.append(dict(run=key,measured_at=date,file=file,qualification=run['qualification']))
        machines[identifier(run['environment'])]=run['environment']
        availability.append(dict(run=key,measured_at=date,lanes=run['availability'],unsupported=raw.get('unsupported',{})))
        if raw.get('steady_checks'):
            availability[-1]['timing_plateaus']=raw['steady_checks']
        if run['qualification']!='qualified':continue
        for row in run['records']:
            row=dict(row)
            mixed_array=row['workload']=='array.copy' and row['track']=='idiomatic'
            constrained_copy=(row['workload'] in ('collections.record_map.get_copy','records.map_get_copy','large-records.map_get_copy')
                              and raw.get('manifest',{}).get('control_policy')!='natural-native-v1')
            if mixed_array or constrained_copy:
                # Mixed historical timed boundaries. Keep absolute results and immutable history.
                row['comparison_group']=identifier([row['comparison_group'],row['language']])
                row['comparability']=('Historical acquisition and cleanup boundaries differ by language.' if mixed_array else
                                      'Historical native control forced copy materialization with a compiler barrier.')
                row.pop('paired_ratio',None)
                row.pop('ratio_control',None)
            tool={field:row.pop(field) for field in ('flags','sources','version','frontend_sha256')}
            tool['executable_sha256']=row['executable_sha256']
            row['build_id']=identifier(tool);toolchains[row['build_id']]=tool
            row['toolchain_id']=identifier([row['language'],tool['version'],tool['flags'],tool['frontend_sha256']])
            ci=row['statistics']['median_ci95'] or [None,None]
            trend.append([date,key,row['machine'],row['comparison_group'],row['workload'],row['size'],row['language'],row['implementation'],row['release'],row['toolchain_id'],row['phase'],row['unit'],row['statistics']['median'],*ci,row['statistics']['n']])
            # Retain distinct implementations and explicit release identities in history.
            # Latest selects the newest validated same-environment measurement per lane.
            k=row['comparison_group'],row['language'],row['implementation'],row.get('release') or '',row['toolchain_id']
            if row['status']=='validated' and (k not in latest or (date,key)>(latest[k][0],latest[k][1])):
                latest[k]=(date,key,row)
    if not history:raise ValueError('no raw runs to publish')
    records=[dict(measured_at=date,run=key,**row) for k,(date,key,row) in sorted(latest.items())]
    workloads={}
    for row in records:
        case=row['workload']
        spec=dict(category=row['category'],operation=row['operation'],element_type=row['element_type'],semantics=row['semantics'])
        if row['category']=='http' and row['track']=='concurrent-http':
            spec.update(protocol=row['configuration']['protocol'],handler='inline',metric=row['operation'],tls=False,payload_bytes=13)
        elif row['category']=='http':
            _,protocol,handler,metric=case.split('.')
            spec.update(protocol='HTTP/2' if protocol=='h2' else 'HTTP/1.1',tls=False,handler=handler,metric=metric,payload_bytes=13,
                        connections=1,outstanding_per_connection=16 if protocol=='h2' else 1)
        workloads[case]=spec
    evidence=[]; allocator_sources=[]; capacity=[]
    for attachment in sorted((results/'raw/evidence').glob('*.json')):
        payload=attachment.read_bytes();sha=hashlib.sha256(payload).hexdigest()
        if attachment.stem!=sha:raise ValueError('evidence digest mismatch')
        info=json.loads(payload)
        if set(info['runs'])-{h['run'] for h in history}:raise ValueError('evidence refers to a missing measurement')
        evidence.append(dict(file=str(attachment.relative_to(results)),sha256=sha,kind=info['kind'],runs=info['runs']))
        if 'client-capacity.json' in info.get('diagnostics',{}):
            capacity.append(dict(runs=info['runs'],evidence=sha,**info['diagnostics']['client-capacity.json']))
        diagnostics=info.get('diagnostics',{}).get('allocation-diagnostics.json',{})
        if diagnostics and 'server_cpu' in diagnostics.get('clyth',{}):
            allocator_sources.append(dict(evidence=str(attachment.relative_to(results)),runs=info['runs'],captured_at=info['captured_at'],lanes=diagnostics))
    metadata=dict(comparison_notes={'array.copy':'Historical mixed acquisition and cleanup boundaries. Use array.owned_copy_lifecycle or array.preallocated_copy for comparisons.',
                        'string.find':'Fixed two-byte needle in four known bytes; specialization is permitted.',
                        'string.counted_search':'Counted runtime input, embedded NULs, varying offsets and needle lengths across seeds.',
                        'map.replace':'Existing keys. Original native hashes and table layouts retained.',
                        'warm-kernel':'After scheduled warmups; JIT tier and timing stability unverified.',
                        'jit-warmup':'Intermediate in-process invocations after the first call and before scheduled measurement.',
                        'verified-timing-plateau':'Four consecutive window medians within 5%, including holdout; at least 50 ms total in every block. Does not identify JIT tier.'},schema_version=1,workloads=workloads,evidence=evidence,methodology='No filtering. Each timed block contributes one median. Paired ratios divide the lane by its native C control in the same block. Units determine favorable direction. Median intervals use exact two-sided binomial order statistics; unavailable for small sample counts.',
                  machines=machines,builds=toolchains,history=sorted(history,key=lambda x:(x['measured_at'],x['run'])),availability=availability)
    if applications:
        metadata['application_portfolio']=sorted(applications,key=lambda a:(a['measured_at'],a['run']))
        frameworks=json.loads((Path(__file__).resolve().parents[1]/'configs/http-frameworks-v1.json').read_text())
        write(results/'applications/frameworks-v1.json',encode(frameworks))
        metadata['application_framework_manifest']='applications/frameworks-v1.json'
        index=dict(schema_version=1,framework_manifest=metadata['application_framework_manifest'],runs=metadata['application_portfolio'])
        index['metric_definitions']={
            'gc_cpu_ns':{'unit':'ns','source':'Go runtime/metrics /cpu/classes/gc/total:cpu-seconds',
                         'scope':'Runtime estimate. Go documents an overestimate, comparable only to other /cpu/classes counters.'},
            'gc_event_cpu_ns':{'unit':'ns','source':'HotSpot unified GC logging',
                               'scope':'Reported GC-event user plus system CPU at 10 ms resolution. Excludes unreported concurrent work.'},
            'pause_ns':{'unit':'ns','scope':'Cumulative elapsed pause time from the named runtime observer.'},
            'throughput_per_mib':{'unit':'operations/s/MiB','scope':'Completed work rate divided by median observed process RSS.'},
            'cpu_ns_per_operation':{'unit':'ns/op','scope':'HTTP process CPU across the measured window, or collection CPU through exit after warmup.'},
            'lifetimes.json':{'scope':'Full process CPU including startup, warmup and termination, per completed operation.'}}
        if capacity:
            index['load_capacity_diagnostics']='applications/client-capacity-v1.json'
            write(results/index['load_capacity_diagnostics'],encode(dict(schema_version=1,observations=capacity)))
        if allocator_sources:
            index['native_allocator_diagnostics']='applications/allocator-v1.json'
            write(results/index['native_allocator_diagnostics'],encode(dict(schema_version=1,order=['malloc','calloc','realloc','free'],
                  observations=sorted(allocator_sources,key=lambda x:(x['captured_at'],x['evidence'])))))
        release_manifest=Path(__file__).resolve().parents[1]/'configs/v1.0.0-applications.json'
        if release_manifest.is_file():
            pinned=json.loads(release_manifest.read_text())
            available={r['run'] for r in applications}
            if set(pinned['runs'].values())<=available:
                index['v1_release']='releases/v1.0.0-applications.json'
                write(results/index['v1_release'],encode(pinned),True)
        write(results/'applications/index.json',encode(index))
        from application_results import render_portfolio
        render_portfolio(results,metadata['application_portfolio'],write)
    payload=encode(dict(**metadata,records=records))
    write(results/'latest.json',payload)
    import io
    out=io.StringIO(newline='');fields=['workload','category','operation','size','element_type','track','phase','language','implementation','release','machine','build_id','toolchain_id','comparison_group','unit','median','n','stdev','iqr','cv','ci_low','ci_high','paired_ratio','run','raw']
    writer=csv.DictWriter(out,fields,extrasaction='ignore');writer.writeheader()
    for row in records:
        ci=row['statistics']['median_ci95'] or [None,None]
        writer.writerow(dict(row,**row['statistics'],ci_low=ci[0],ci_high=ci[1],paired_ratio=row.get('paired_ratio',{}).get('median')))
    write(results/'summary.csv',out.getvalue().encode())
    chart=io.StringIO(newline=''); series=csv.writer(chart)
    series.writerow(['measured_at','run','machine','comparison_group','workload','size','language','implementation','release','toolchain_id','phase','unit','median','ci_low','ci_high','blocks'])
    series.writerows(sorted(trend,key=lambda r:(r[0],r[1],r[3],r[7],r[8] or '')))
    write(results/'charts/history.csv',chart.getvalue().encode())
    write(results/'charts/index.json',encode({'schema_version':1,'datasets':['../summary.csv','history.csv'],'history':'../latest.json','separate_by':['comparison_group','unit','machine','track','phase']}))
    catalog=Path(__file__).resolve().parents[1]/'configs/v1.0.0-baseline.json'
    if catalog.exists() and set(json.loads(catalog.read_text())['sources'].values()) <= {r['run'] for r in history}:
        from release_report import render
        render(results,catalog,history,write)
    print(f'{len(records)} validated result series, {len(history)} immutable runs')


if __name__=='__main__':
    ap=argparse.ArgumentParser(description=__doc__);ap.add_argument('--results',type=Path,default=RESULTS)
    publish(ap.parse_args().results)
