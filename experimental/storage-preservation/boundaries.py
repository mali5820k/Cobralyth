# SPDX-FileCopyrightText: 2022 Muhammad H. Ali (mali5820k)
# SPDX-License-Identifier: MIT
"""Exercise escape, view, exception, thread and native boundaries through the public CLI."""
import gzip
import json
import re
import subprocess
import sys
from candidate import ROOT,WORK,HERE,BASE

def verify(lane):
    result={}
    for ident,cli in [('baseline',BASE/'bin/clythc'),(lane,WORK/(lane+'-sdk')/'bin/clythc')]:
        rows={}
        for name in ('frame','frame-children','recursive-outcome','native-ownership','native-pair','exception-unwind','routine-borrow-join','routine-loan-record','worker-private-storage','routine-nested-shared','dead-view','unsafe-worker','routine-loan-call','collection-reduce','reentrant'):
            src=ROOT/'tests/conformance'/(name+'.clyth')
            if name=='frame':src=HERE/'frame.clyth'
            if name=='reentrant':
                src=WORK/'reentrant.clyth'
                archived=ROOT/'benchmarks/results/experiments/storage-preservation-2026-11-28/inputs/reentrant.clyth.gz'
                src.write_bytes(gzip.decompress(archived.read_bytes()))
            dest=WORK/('boundary-'+name+'-'+ident)
            p=subprocess.run([cli,'build',src,'-o',dest,'--emit-llvm',dest.with_suffix('.ll')],capture_output=True)
            entry=dict(compile=p.returncode)
            if p.returncode:
                assert name in ('routine-borrow-join','routine-nested-shared','dead-view','unsafe-worker','routine-loan-call','reentrant'),(name,p.stderr)
                entry['diagnostic']=p.stderr.decode().strip().splitlines()[-1]
                if name=='reentrant':
                    assert 'unsupported global type' in entry['diagnostic']
            else:
                out=subprocess.run([dest],capture_output=True)
                assert out.returncode==0,(name,out.stderr)
                entry['exit']=out.returncode
                if name=='frame' and ident!='baseline':
                    ir=dest.with_suffix('.ll').read_text()
                    def count(f):
                        return re.search(r'^define [^\n]*@k.result\.'+f+r'\([^\n]*?\n.*?^}',ir,re.M|re.S)[0].count('load i1,ptr @kite.frame.')
                    assert count('privateUse')==2 and count('replaced')==count('opaqueUse')==0
            rows[name]=entry
        result[ident]=rows
    assert [[(n,x['compile'],x.get('exit')) for n,x in report.items()] for report in result.values()][0]==[(n,x['compile'],x.get('exit')) for n,x in result[lane].items()]
    (WORK/(lane+'-boundaries.json')).write_text(json.dumps(result,indent=2)+'\n')
if __name__=='__main__':
    (WORK/'reentrant.clyth').write_text('''Vector<Map<int64,int64>> tables=new Vector<Map<int64,int64>>();
int64 reset(int64 n,int64 x) { tables[0].clear(); return n+1; }
int32 main() { Map<int64,int64> m=new Map<int64,int64>(); tables.push(m);
int64 i=0; while(i<12) { tables[0].put(i,i); i=i+1; }
if(tables[0].reduceValues(0,reset)!=1) { return 1; } return 0; }
''')
    verify(sys.argv[1])
