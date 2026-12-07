#!/usr/bin/env python3
import argparse,hashlib,json,os,random,statistics,subprocess
from pathlib import Path
p=argparse.ArgumentParser();p.add_argument('--baseline',type=Path,required=True);p.add_argument('--candidate',type=Path,required=True);p.add_argument('--out',type=Path,required=True);a=p.parse_args();lanes={'baseline':a.baseline.resolve(),'candidate':a.candidate.resolve()};cpu=min(os.sched_getaffinity(0));hashes={k:hashlib.sha256(v.read_bytes()).hexdigest() for k,v in lanes.items()};rows=[]
for rep in range(-1,5):
 order=list(lanes);random.Random(929+rep).shuffle(order)
 for lane in order:
  q=subprocess.run(['taskset','-c',str(cpu),lanes[lane]],capture_output=True,text=True,check=True,timeout=60);ns,count,checksum=map(int,q.stdout.strip().split(','));assert count==100000000 and checksum==sum(i%127 for i in range(2000))
  if rep>=0:rows.append({'lane':lane,'rep':rep,'elapsed_ns':ns,'bytes':count,'checksum':checksum});print(lane,round(ns/1e6,2),flush=True)
summary={k:statistics.median(x['elapsed_ns']/1e6 for x in rows if x['lane']==k) for k in lanes}
for k,v in lanes.items():assert hashlib.sha256(v.read_bytes()).hexdigest()==hashes[k]
a.out.parent.mkdir(parents=True,exist_ok=True);a.out.write_text(json.dumps({'status':'PASS','cpu':cpu,'median_ms_per_100MB':summary,'speedup':summary['baseline']/summary['candidate'],'binary_sha256':hashes,'samples':rows,'scope':'Same held-pointer -> owned string loop; same runtime and source, compiler proof only. import web activates synchronized MECC; no server is running.'},indent=2))
