# SPDX-FileCopyrightText: 2022 Muhammad H. Ali (mali5820k)
# SPDX-License-Identifier: MIT
"""Verify installed code against measured programs and unchanged public application controls."""
import json
import sys
from pathlib import Path
from panel import AREA,OUT,SDK,ROOT,WORK,digest,run

def verify(release):
    report={};base=AREA/'shipping';base.mkdir(exist_ok=True)
    corpus=ROOT/'.build/storage-proof'
    for role, sdk in [('previous',SDK),('candidate',release)]:
        dest=base/role;dest.mkdir(exist_ok=True)
        files={'families':corpus/'families.clyth','scalar':ROOT/'experimental/table-study/workload.clyth',
               'read':AREA/'read.clyth','cold':AREA/'cold.clyth','records':WORK/'production-legacy.clyth',
               'permuted':WORK/'production-legacyperm.clyth','mutable':WORK/'production-mixed.clyth'}
        evidence={}
        for prog,path in files.items():
            exe=dest/prog;run(sdk/'bin/clythc','build',path,'-o',exe);run(sdk/'libexec/audit_no_gnu_abi.sh',exe)
            if prog=='families':assert run(exe,cwd=corpus,capture_output=True).stdout==(corpus/'expected-index').read_bytes()
            if prog=='scalar':run(exe,cwd=corpus/'storage-projection-confirm-20261128/dense-16384',capture_output=True)
            evidence[prog]=digest(exe)
        module=dest/'h2wire.cmod';exe=dest/'h2o'
        run(sdk/'bin/clythc','build-module',ROOT/'packages/native/h2o','--name','h2wire','-o',module)
        run(sdk/'bin/clythc','build',ROOT/'benchmarks/clyth/h2o/plaintext.clyth','--module','h2wire='+str(module),'-o',exe)
        run(sdk/'libexec/audit_no_gnu_abi.sh',exe);evidence['h2o']=digest(exe)
        expected=json.loads((sdk/'ExternalLicenses.json').read_bytes())['components']
        actual=json.loads((dest/'records.licenses.json').read_bytes())['components']
        for name in ('cc','tables-boost-unordered','tables-unordered-dense','tables-wyhash-lineage'):
            a=next(x for x in actual if x['id']==name);b=next(x for x in expected if x['id']==name)
            assert a==b,name
        report[role]=evidence
    for name in ('families','h2o','scalar'):assert report['candidate'][name]==report['previous'][name],name
    for name,path in [('read',AREA/'demand-production-read'),('cold',AREA/'demand-production-cold'),('records',WORK/'demand-production-legacy'),('permuted',WORK/'demand-production-legacyperm'),('mutable',WORK/'demand-production-mixed')]:
        assert report['candidate'][name]==digest(path),name
    (OUT/'shipping.json').write_text(json.dumps(dict(release=release.name,programs=report,verifiedNoticeComponents=['cc','tables-boost-unordered','tables-unordered-dense','tables-wyhash-lineage']),indent=2)+'\n')
if __name__=='__main__':verify(Path(sys.argv[1]).resolve(strict=True))
