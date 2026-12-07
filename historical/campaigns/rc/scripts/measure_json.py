#!/usr/bin/env python3
"""Bounded JSON regression check; existing upstream/FFI/native algorithms."""
import argparse,hashlib,json,os,random,statistics,subprocess
from pathlib import Path
p=argparse.ArgumentParser();p.add_argument('--baseline',type=Path,required=True);p.add_argument('--candidate',type=Path,required=True);p.add_argument('--out',type=Path,required=True);p.add_argument('--reps',type=int,default=5);a=p.parse_args();a.out.mkdir(parents=True,exist_ok=True)
lanes={'C':a.baseline/'yyjson-c','FFI':a.baseline/'yyjson-ffi','baseline':a.baseline/'yyjson-native','candidate':a.candidate/'yyjson-native','baseline-buffer':a.baseline/'yyjson-native-borrowed','candidate-buffer':a.candidate/'yyjson-native-borrowed'};hashes={k:hashlib.sha256(v.read_bytes()).hexdigest() for k,v in lanes.items()};cpu=min(os.sched_getaffinity(0));rows=[];summary=[];inputs={}
corpora={'100MB-ascii':b'{"text":"'+b'x'*100000000+b'"}','objects':json.dumps([{'id':i,'name':'User '+str(i),'active':True} for i in range(1000)],separators=(',',':')).encode(),'unicode':json.dumps({'text':'é漢字😀'*1000},ensure_ascii=False).encode()}
for name,data in corpora.items():
 f=a.out/(name+'.json');f.write_bytes(data);inputs[name]=hashlib.sha256(data).hexdigest();expected=json.loads(data)
 def run(lane,operation,count):
  q=subprocess.run(['taskset','-c',str(cpu),lanes[lane],operation,str(count),f],capture_output=True,check=True,timeout=120);return json.loads(q.stdout)
 for lane in lanes:assert run(lane,'check',1)==expected,(name,lane)
 for operation in ['parse','stringify']:
  count=1 if len(data)>1000000 else 20
  cal=run('C',operation,count);count=max(1,min(10000,int(count*30000000/max(1,cal['elapsed_ns']))))
  for lane in lanes:run(lane,operation,count)
  checksum=None
  for rep in range(a.reps):
   order=list(lanes);random.Random(113+rep).shuffle(order)
   for lane in order:
    value=run(lane,operation,count)
    # Upstream/FFI parse checksums encode a different internal value tag;
    # semantic output was compared above. Check same native lanes exactly.
    if lane not in ['C','FFI']:
     if checksum is None:checksum=value['checksum']
     assert value['checksum']==checksum,(name,operation,lane)
    rows.append(dict(corpus=name,operation=operation,lane=lane,rep=rep,count=count,ns_per_op=value['elapsed_ns']/count,checksum=value['checksum']))
  for lane in lanes:
   v=[x['ns_per_op'] for x in rows if x['corpus']==name and x['operation']==operation and x['lane']==lane];summary.append(dict(corpus=name,bytes=len(data),operation=operation,lane=lane,median_ns=statistics.median(v),min_ns=min(v),max_ns=max(v)))
  print(name,operation,[(x['lane'],round(x['median_ns']/1e6,3)) for x in summary[-len(lanes):]],flush=True)
for lane,path in lanes.items():assert hashlib.sha256(path.read_bytes()).hexdigest()==hashes[lane]
(a.out/'results.json').write_text(json.dumps(dict(status='PASS',cpu=cpu,repetitions=a.reps,binary_sha256=hashes,input_sha256=inputs,summary=summary,samples=rows,scope='Existing strict/raw-number yyjson profile; identical payloads and parse/stringify operations. Large case is one 100 MB ASCII string. Timers exclude input loading. No JSON implementation changes.'),indent=2))
