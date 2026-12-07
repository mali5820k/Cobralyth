#!/usr/bin/env python3
"""Pinned interleaved numeric-profile C / Clyth FFI / native controls."""
import argparse,hashlib,json,math,os,random,statistics,struct,subprocess,time
from pathlib import Path
p=argparse.ArgumentParser();p.add_argument('--controls',type=Path,required=True);p.add_argument('--out',type=Path,required=True);p.add_argument('--baseline',type=Path);p.add_argument('--reps',type=int,default=7);a=p.parse_args();o=a.out.resolve();o.mkdir(parents=True,exist_ok=True);rng=random.Random(121030);cpu=min(os.sched_getaffinity(0))
lanes={n:(a.controls/b).resolve() for n,b in [('C','yyjson-c'),('FFI','yyjson-ffi'),('native-value','yyjson-native'),('native-borrowed-buffer','yyjson-native-borrowed')]}
if a.baseline:
 lanes.update({'previous-value':(a.baseline/'yyjson-native').resolve(),'previous-borrowed-buffer':(a.baseline/'yyjson-native-borrowed').resolve()})
integers=[rng.randrange(-(1<<63),1<<64) for _ in range(100000)]
floats=[]
while len(floats)<100000:
 v=struct.unpack('<d',struct.pack('<Q',rng.getrandbits(64)))[0]
 if math.isfinite(v):floats.append(v)
corpora={'integers':integers,'floats':floats,'mixed':[{'id':i,'real':floats[i],'uint':integers[i],'ok':True,'text':'json'} for i in range(10000)]};rows=[];summary=[];hashes={};start=time.monotonic()
def call(exe,op,count,file):
 q=subprocess.run(['taskset','-c',str(cpu),exe,op,str(count),file],capture_output=True,timeout=120,check=True);return q
for name,value in corpora.items():
 f=o/(name+'.json');f.write_text(json.dumps(value,separators=(',',':')));hashes[name]=hashlib.sha256(f.read_bytes()).hexdigest()
 expected=None
 for lane,exe in lanes.items():
  output=call(exe,'check',1,f).stdout
  if expected is None:expected=output
  assert output==expected,(name,lane,'output mismatch')
 for op in ['parse','write']:
  count=10
  for lane,exe in lanes.items():call(exe,op,1,f)
  for rep in range(a.reps):
   order=list(lanes);rng.shuffle(order)
   for lane in order:
    begin=time.monotonic();q=call(lanes[lane],op,count,f);m=json.loads(q.stdout);rows.append(dict(corpus=name,operation=op,lane=lane,rep=rep,ns=m['elapsed_ns']/count,process_seconds=time.monotonic()-begin,checksum=m['checksum']))
  for lane in lanes:
   ns=[v['ns'] for v in rows if v['corpus']==name and v['operation']==op and v['lane']==lane];summary.append(dict(corpus=name,bytes=f.stat().st_size,operation=op,lane=lane,median_ns=statistics.median(ns),min_ns=min(ns),max_ns=max(ns)))
result=dict(status='PASS',cpu=cpu,repetitions=a.reps,seed=121030,scope='Default numeric parse flags 0, native Schubfach output; no raw-number shortcut. Checksums/output equal. CPU pinned, interleaved lanes; process memory/CPU covered separately by resource controls.',binary_sha256={n:hashlib.sha256(f.read_bytes()).hexdigest() for n,f in lanes.items()},input_sha256=hashes,summary=summary,rows=rows,seconds=time.monotonic()-start)
(o/'results.json').write_text(json.dumps(result,indent=2));print(json.dumps(summary,indent=2))
