#!/usr/bin/env python3
"""Frozen binaries, matched inputs, pinned interleaved return-value control."""
import argparse,csv,hashlib,json,os,random,statistics,subprocess,time
from pathlib import Path
p=argparse.ArgumentParser();p.add_argument('--baseline',type=Path,required=True);p.add_argument('--candidate',type=Path,required=True);p.add_argument('--out',type=Path,required=True);p.add_argument('--reps',type=int,default=9);a=p.parse_args();out=a.out.resolve();out.mkdir(parents=True,exist_ok=True)
corpora={'100MB-ascii':b'{"text":"'+b'x'*100_000_000+b'"}', 'objects':json.dumps([{'id':i,'name':'User '+str(i),'active':True} for i in range(3000)],separators=(',',':')).encode(),'unicode':json.dumps({'text':'é漢字😀'*10000},ensure_ascii=False).encode(),'escaped':json.dumps({'text':'\n\t"\\\x00'*10000}).encode()}
lanes={n:p.resolve() for n,p in {'C':a.baseline/'yyjson-c','FFI':a.baseline/'yyjson-ffi','baseline-value':a.baseline/'yyjson-native','baseline-buffer':a.baseline/'yyjson-native-borrowed','candidate-value':a.candidate/'yyjson-native','candidate-buffer':a.candidate/'yyjson-native-borrowed'}.items()};cpu=min(os.sched_getaffinity(0));hashes={n:hashlib.sha256(p.read_bytes()).hexdigest() for n,p in lanes.items()};rows=[];summary=[];start=time.monotonic()
def run(exe,op,count,file):
 return subprocess.run([str((a.baseline/'resource-run').resolve()),'taskset','-c',str(cpu),str(exe),op,str(count),str(file)],capture_output=True,timeout=120,check=True)
for name,data in corpora.items():
 file=out/(name+'.json');file.write_bytes(data);size=len(data);expected=json.loads(data)
 for lane,exe in lanes.items():assert json.loads(run(exe,'check',1,file).stdout)==expected,(name,lane)
 count=1 if size>1000000 else 10
 d=json.loads(run(lanes['C'],'stringify',count,file).stdout);count=max(1,min(10000,int(count*60000000/max(1,d['elapsed_ns']))))
 for exe in lanes.values():run(exe,'stringify',count,file)
 for rep in range(a.reps):
  order=list(lanes);random.Random(rep+1719).shuffle(order)
  for lane in order:
   proc=run(lanes[lane],'stringify',count,file);d=json.loads(proc.stdout);metrics=proc.stderr.decode().split('__RESOURCE__ ')[-1].split()
   rows.append({'corpus':name,'bytes':size,'lane':lane,'rep':rep,'iterations':count,'ns_per_op':d['elapsed_ns']/count,'checksum':d['checksum'],'process_user_cpu_seconds':float(metrics[0]),'process_system_cpu_seconds':float(metrics[1]),'process_peak_rss_kib':int(metrics[2])})
 for lane in lanes:
  xs=[r['ns_per_op'] for r in rows if r['corpus']==name and r['lane']==lane];summary.append({'corpus':name,'bytes':size,'lane':lane,'median_ns':statistics.median(xs),'min_ns':min(xs),'max_ns':max(xs)})
 print(name,[(s['lane'],round(s['median_ns']/1e6,3)) for s in summary[-6:]],flush=True)
 result={'status':'PASS','cpu':cpu,'repetitions':a.reps,'seconds':time.monotonic()-start,'binary_sha256':hashes,'corpus_sha256':{n:hashlib.sha256(d).hexdigest() for n,d in corpora.items()},'summary':summary,'samples':rows,'scope':'Strict/raw-number JSON profile. Stringify timer excludes parse/file load; process CPU/RSS includes both. 100MB case is a single ASCII string. Sources and binaries frozen throughout measurements.'}
 (out/'results.json').write_text(json.dumps(result,indent=2))
 with (out/'summary.csv').open('w') as f:w=csv.DictWriter(f,fieldnames=list(summary[0]));w.writeheader();w.writerows(summary)
for n,p in lanes.items():assert hashlib.sha256(p.read_bytes()).hexdigest()==hashes[n]
