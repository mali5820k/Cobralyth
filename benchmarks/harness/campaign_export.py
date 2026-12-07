# SPDX-FileCopyrightText: 2022 Muhammad H. Ali (mali5820k)
# SPDX-License-Identifier: MIT
"""Publish committed campaign observations without building or running benchmark applications."""
import gzip
import hashlib
import json
from pathlib import Path
from types import SimpleNamespace

from common import BENCH, ROOT, encode
from publish import publish, write


def load(path):
    return json.loads(path.read_bytes())


def put_raw(target, serialized, compressed=None):
    key = hashlib.sha256(serialized).hexdigest()
    path = target/'raw'/(key+'.json.gz')
    if path.exists():
        if gzip.decompress(path.read_bytes()) != serialized:
            raise ValueError(f'raw conflict: {path}')
    else:
        write(path, compressed or gzip.compress(serialized, mtime=0), True)
    return key


def partial_app(area, group):
    parent = ROOT/'.build/http-portfolio'/(area.name+'-'+group)
    concurrent = group == 'concurrent'
    signature = parent/('inputs.json' if concurrent else 'measurement-inputs.json')
    if not signature.exists():
        return
    frozen = load(signature)
    part = parent/'partial.json'
    doc = load(part) if part.exists() else dict(schema=1, utc=load(area/'prep-time.json')['finished'],
        kind='http-concurrent' if concurrent else 'runtime-efficiency', errors=[], unsupported={})
    for k in ('settings','lanes','host'):
        if k in doc and doc[k] != frozen[k]:
            raise ValueError(f'mismatched partial inputs: {parent}')
        doc[k] = frozen[k]
    rows = []
    for f in sorted(parent.glob('*/complete.json' if concurrent else '*/measurement.json')):
        sample = load(f)
        for row in sample if concurrent else [sample]:
            if row['lane'] not in frozen['lanes'] or row['failures'] or row.get('operations',row.get('requests',0)) <= 0:
                raise ValueError(f'invalid committed observation: {f}')
            rows.append(row)
    if rows:
        doc.update(rows=rows, partial=True)
        return doc


def export(area, target=None):
    target = target or BENCH/'results'
    inputs = load(area/'inputs.json')
    groups = {}
    for name, *_ in inputs['commands']:
        receipt = area/'receipts'/(name+'.json')
        keys = []
        status = 'incomplete'
        if receipt.exists():
            record = load(receipt)
            for file in record['raw']:
                # Recover from the local job outbox even if the checkout was relocated.
                p = area/'jobs'/name/'raw'/Path(file).name
                packed = p.read_bytes()
                raw = gzip.decompress(packed)
                if hashlib.sha256(raw).hexdigest()+'.json.gz' != p.name:
                    raise ValueError(f'corrupt group receipt: {p}')
                keys.append(put_raw(target,raw,packed))
            status = 'completed'
        elif list((area/'jobs'/name/'raw').glob('*.json.gz')):
            # The worker may have flushed its final stream before the coordinator died.
            files=list((area/'jobs'/name/'raw').glob('*.json.gz'))
            if len(files)!=1:
                raise ValueError('ambiguous unreceipted worker output: '+name)
            f=files[0]; serialized=gzip.decompress(f.read_bytes())
            if hashlib.sha256(serialized).hexdigest()+'.json.gz'!=f.name:
                raise ValueError('invalid unreceipted digest: '+str(f))
            data=json.loads(serialized)
            data['partial']=True
            keys.append(put_raw(target,encode(data)))
            status='partial'
        elif name in ('matched-import','h2o-import'):
            # A measured native task and its serialization are separate resumable jobs.
            from import_campaign import observations
            native=area/'native' if name=='matched-import' else None
            receipt=native/'suite.json' if native else area/'h2o/h2o-pair.json'
            if receipt.exists() and (not native or 'collections' in load(receipt)['groups']):
                opts=SimpleNamespace(suite=native,h2=None if native else receipt,
                    h2_provenance=area/'h2-provenance.json',h2_lanes=None,audit=None)
                for data in observations(opts):
                    data['partial']=True
                    keys.append(put_raw(target,encode(data)))
                status='partial'
        elif name.startswith('eff-') or name=='concurrent':
            recovered = partial_app(area,name)
            if recovered:
                keys.append(put_raw(target,encode(recovered)))
                status = 'partial'
        elif name.startswith('matrix-'):
            checkpoint = area/'blocks'/name[7:]/'partial.json'
            if checkpoint.exists():
                recovered = load(checkpoint)
                if recovered['rows']:
                    recovered['partial'] = True
                    keys.append(put_raw(target,encode(recovered)))
                    status = 'partial'
        groups[name] = dict(status=status,raw=keys)
    # Capture the original environment and independent load-capacity observations.
    # These are the run's own receipts, including when publication happens on a later date.
    manifests = {}
    for name in ('inputs.json','matrix.json','catalogs.json','client-capacity.json','prep-time.json'):
        path = area/name
        if path.is_file():
            data=path.read_bytes(); key=hashlib.sha256(data).hexdigest()
            ref='campaigns/evidence/'+key+'.json'
            write(target/ref,data,True)
            manifests[name]=ref
    summary = dict(schema_version=1,campaign=area.name,release=inputs['release'],groups=groups,evidence=manifests)
    data = encode(summary)
    key=hashlib.sha256(data).hexdigest()
    folder=target/'campaigns'/area.name
    write(folder/(key+'.json'),data,True)
    write(folder/'index.json',data)
    # Link this specific run to the existing website evidence catalog. Recovery may
    # happen much later, so use the captured host and tools from the original run.
    diagnostics={}
    if 'client-capacity.json' in manifests:
        diagnostics['client-capacity.json']=load(target/manifests['client-capacity.json'])
    attachment=encode(dict(kind='campaign-manifest',schema_version=1,
        runs=sorted({sha for group in groups.values() for sha in group['raw']}),
        campaign_manifest=str((folder/(key+'.json')).relative_to(target)),
        host=inputs['host'],tools=inputs['toolchains'],diagnostics=diagnostics))
    write(target/'raw/evidence'/(hashlib.sha256(attachment).hexdigest()+'.json'),attachment,True)
    publish(target)
    from campaign_charts import chart_index
    write(folder/'charts.json', encode(chart_index(target, area.name)))
    return summary
