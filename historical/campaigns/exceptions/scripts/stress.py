#!/usr/bin/env python3
"""Repeat generated exception/concurrency binaries, preserving every exit result."""
import argparse,json,subprocess,time
from pathlib import Path
p=argparse.ArgumentParser();p.add_argument('--binaries',type=Path,required=True);p.add_argument('--out',type=Path,required=True);a=p.parse_args();a.out.mkdir(parents=True,exist_ok=True);rows=[]
for name,count in [('thread_promise',100),('pool_failure',50),('catch_pointer_escape',100),('array_construction',100),('temporary_destructor',100)]:
 start=time.monotonic();row={'test':name,'iterations':count,'status':'PASS'}
 for iteration in range(count):
  q=subprocess.run([a.binaries/name],capture_output=True,text=True,timeout=40)
  if q.returncode or ('HEAP_FINAL' in q.stderr and 'HEAP_FINAL 0 0' not in q.stderr):row.update(status='FAIL',iteration=iteration,exit=q.returncode,stderr=q.stderr);break
 row['seconds']=time.monotonic()-start;rows.append(row);print(json.dumps(row),flush=True)
(a.out/'results.json').write_text(json.dumps({'status':'PASS' if all(x['status']=='PASS' for x in rows) else 'FAIL','rows':rows},indent=2))
raise SystemExit(0 if all(x['status']=='PASS' for x in rows) else 1)
