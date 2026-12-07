# SPDX-FileCopyrightText: 2022 Muhammad H. Ali (mali5820k)
# SPDX-License-Identifier: MIT
"""Verify source, native gates, raw timing coverage, installed selectors, and checkpoint lineage."""
import argparse
import gzip
import hashlib
import json
import subprocess
from pathlib import Path
from measure import ROOT, SDK, sha

def verify(root):
    final=root/'values';lane='column-scoped-values'
    old=root.with_name('clone-locality-2026-11-29');old_count=0
    for line in (old/'SHA256SUMS').read_text().splitlines():
        digest,name=line.split(None,1)
        assert sha(old/name.lstrip('*'))==digest
        old_count+=1
    gates=json.loads(gzip.decompress((root/('gates-'+lane+'.json.gz')).read_bytes()))
    extra=json.loads(gzip.decompress((root/('failure-'+lane+'.json.gz')).read_bytes()))
    assert all(row['abiPassed'] and row['exit']==0 for row in gates['cases'].values())
    assert all(len(v)>=2 for v in gates['audit'].values())
    for samples in gates['audit'].values():
        assert all(v['exit']==int(v['ordinal']!=0) and v['live']==v['liveBytes']==0 for v in samples)
    for rows in extra.values():
        for ordinal,code,attempts,peak,live,remaining in rows:
            assert code==int(ordinal!=0) and not live and not remaining
    gen=gates['generations'];assert len(gen)==2 and gen[0]['elf']==gen[1]['elf'] and gen[0]['llvm']==gen[1]['llvm']
    receipt=json.loads((final/'source.json').read_bytes())
    assert receipt['sdk'][lane]['frontend']==gen[0]['elf'] and receipt['archiveSHA256']==sha(final/'source.tar.gz')
    panels={}
    for p in final.glob('*.json'):
        doc=json.loads(p.read_bytes())
        if 'samples' not in doc:continue
        assert not doc.get('failed')
        keys=[(r['case'],r['lane'],r['block']) for r in doc['samples']]
        assert len(set(keys))==len(keys)
        for c,l in {(c,l) for c,l,_ in keys}:
            assert {b for a,x,b in keys if a==c and x==l}==set(range(doc['blocks']+1))
        panels[p.name]=dict(blocks=doc['blocks'],samples=len(keys))
    selector=subprocess.check_output(['python3','-B',ROOT/'scripts/verify-release.py','--development'],text=True).splitlines()
    sourcecheck=subprocess.check_output(['python3','-B',ROOT/'scripts/audit-licenses.py'],text=True).strip()
    return dict(candidate=lane,base=SDK.name,priorChecksums=old_count,nativeCases=len(gates['cases']),
                injectedFailures=sum(len(v)-1 for v in gates['audit'].values())+sum(len(v)-1 for v in extra.values()),
                generations=gen,sourceArchive=receipt['archiveSHA256'],panels=panels,selectors=selector,licensing=sourcecheck)
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('root',type=Path);a=p.parse_args()
    print(json.dumps(verify(a.root),indent=2))
