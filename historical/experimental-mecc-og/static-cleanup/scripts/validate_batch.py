#!/usr/bin/env python3
"""Coherent focused compiler/ownership batch; separate from actual self-host gate."""
from pathlib import Path
import argparse,json,subprocess,time,os
ROOT=Path(__file__).resolve().parents[3]
p=argparse.ArgumentParser();p.add_argument('--compiler',type=Path,required=True);p.add_argument('--zig',type=Path,required=True);p.add_argument('--work',type=Path,required=True);a=p.parse_args();w=a.work.resolve();w.mkdir(parents=True,exist_ok=True);rows=[]
commands=[(name,['python','og/scripts/validate_language.py','--compiler',str(a.compiler.resolve()),'--zig',str(a.zig.resolve()),'--manifest',manifest,'--work',str(w/name)]) for name,manifest in [('language','og/tests/language/cases.json'),('closure','og/closure/tests/cases.json'),('cleanup','og/closure-finish/tests/cases.json'),('core-native','og/tests/core_native/cases.json'),('static-cleanup','og/static-cleanup/tests/cases.json')]]
commands += [('move-evidence',['python','og/static-cleanup/scripts/transfer_evidence.py','--suite',str(w/'static-cleanup'),'--manifest','og/static-cleanup/tests/cases.json','--output',str(w/'move-evidence.json')]),('native-balance',['python','og/scripts/validate_native_allocations.py','--build-logs',str(w/'static-cleanup'),'--zig',str(a.zig.resolve()),'--manifest','og/static-cleanup/tests/cases.json','--work',str(w/'native-balance')])]
for name,cmd in commands:
 t=time.monotonic()
 with (w/(name+'.log')).open('w') as log:q=subprocess.run(cmd,cwd=ROOT,stdout=log,stderr=subprocess.STDOUT)
 rows.append(dict(name=name,code=q.returncode,seconds=round(time.monotonic()-t,3)));print(name,q.returncode,flush=True)
 (w/'batch.json').write_text(json.dumps(dict(status='PASS' if all(x['code']==0 for x in rows) else 'FAIL',complete=False,rows=rows),indent=2)+'\n')
result=dict(status='PASS' if all(x['code']==0 for x in rows) else 'FAIL',complete=True,rows=rows);(w/'batch.json').write_text(json.dumps(result,indent=2)+'\n');raise SystemExit(result['status']!='PASS')
