# SPDX-FileCopyrightText: 2022 Muhammad H. Ali (mali5820k)
# SPDX-License-Identifier: MIT
"""Import release qualification comparisons with their native algorithms and timing boundaries."""
import argparse
from datetime import datetime,timezone
import json
from pathlib import Path
from common import ROOT,digest,host,save_raw


def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('receipt',type=Path)
    ap.add_argument('--kind',choices=('strings','lists'),required=True)
    a=ap.parse_args()
    result=json.loads(a.receipt.read_text())
    raw=dict(schema=1,kind='provider-comparison',host=host(),input_receipt=digest(a.receipt),
             utc=datetime.fromtimestamp(a.receipt.stat().st_mtime,timezone.utc).isoformat(),
             settings={'cpu':result['cpu']},track='matched-provider',cases={},rows=[],lanes={})
    if a.kind=='strings':
        for case,sem in dict(copy='Independent counted-string copy, mutation and drop.',concat='Independent copy, append the source and drop.',
                             search='Counted substring search including embedded NUL.',slice='Construct, observe and destroy an independent owning substring.',
                             families='Tokenize source, fold identifier families, count and emit the full ordered concordance. Clock includes process launch and exit.').items():
            raw['cases'][case]=dict(id='provider.'+case,type='counted-bytes',semantics=sem,
                                    phase='whole-application' if case=='families' else 'warm-kernel',unit='ns/process' if case=='families' else 'ns/op')
        for r in result['rows']:
            case=r['case'];src='families' if case=='families' else 'string'
            lane=r['lane'];key=src+'-'+lane
            files={'workload.clyth':result['sha256'][src+'.clyth']}
            if lane=='native-stc':
                csrc=ROOT/'experimental/containers/controls/string.c'
                files={str(csrc.relative_to(ROOT)):digest(csrc)}
            files['inputDataSha256']=result['sha256']['source-index.input'] if src=='families' else result['stringInputSha256']
            raw['lanes'][key]=dict(language='c' if lane=='native-stc' else 'clyth',release=result['release'].get(lane),
                    implementation='stc-cstr-counted' if lane=='native-stc' else 'public-counted-string',
                    version='Zig 0.16.0',flags=['-O2','musl'],status='built',source_sha256=files,executable_sha256=result['sha256'][key])
            raw['rows'].append(dict(r,lane=key,size=r['ops']))
        for series in ('primary','confirmation'):
            record=dict(raw,rows=[r for r in raw['rows'] if r['series']==series],
                        settings=dict(raw['settings'],schedule=series))
            save_raw(record)
    else:
        ids={'cc':'cc-native-doubly-linked','stc':'stc-circular-singly-linked','mlib':'mlib-dualf-singly-linked','clyth':'cc-clyth-doubly-linked'}
        for lane,implementation in ids.items():
            raw['lanes'][lane]=dict(language='clyth' if lane=='clyth' else 'c',implementation=implementation,
                version='Zig 0.16.0',release=result['release'] if lane=='clyth' else None,flags=['-O2','musl'],status='built',
                executable_sha256=result['sha256'][lane],source_sha256=result['sources'])
        for case,sem in dict(append='Append to an empty list.',prepend='Prepend to an empty list.',walk='Sum all elements in forward order.',
                             clone_check_drop='Independently copy, validate every element in order and drop the copy.',clear='Destroy all nodes.').items():
            raw['cases'][case]=dict(id='provider.list.'+case,type='i32',semantics=sem,phase='warm-kernel',unit='ns/op')
        raw['rows']=[dict(r,warmup=r['block']==0) for r in result['rows']]
        save_raw(raw)
if __name__=='__main__':main()
