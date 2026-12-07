#!/usr/bin/env python3
import argparse,json,csv,subprocess,os,random,statistics,hashlib,time
from pathlib import Path
p=argparse.ArgumentParser();p.add_argument('--baseline',type=Path,required=True);p.add_argument('--window',type=Path,required=True);p.add_argument('--candidate',type=Path,required=True);p.add_argument('--out',type=Path,required=True);p.add_argument('--reps',type=int,default=7);a=p.parse_args();d=a.out.resolve();d.mkdir(parents=True,exist_ok=True)
objects={'tiny':{'enabled':True,'name':'Clyth','n':42},'rest':{'users':[{'id':i,'name':'User '+str(i),'active':True} for i in range(50)]},'large-object':{'key'+str(i):i for i in range(2048)},'numbers':[i*1.125e-12 for i in range(1000)],'unicode':{'text':'é漢字😀'*1000},'escaped':{'text':'\n\t"\\\x00'*1000},'whitespace':list(range(1000))}
corpora={n:json.dumps(x,ensure_ascii=False,separators=(',',':')).encode() for n,x in objects.items()};corpora['whitespace']=json.dumps(objects['whitespace'],indent=8).encode();corpora['100MB']=b'{"text":"'+b'x'*100000000+b'"}'
lanes={'C':a.baseline/'yyjson-c','FFI':a.baseline/'yyjson-ffi','baseline':a.baseline/'yyjson-native','window':a.window/'yyjson-native','candidate':a.candidate/'yyjson-native'};lanes={n:x.resolve() for n,x in lanes.items()};hashes={n:hashlib.sha256(x.read_bytes()).hexdigest() for n,x in lanes.items()};cpu=min(os.sched_getaffinity(0));samples=[];summary=[]
for name,raw in corpora.items():
 f=d/(name+'.json');f.write_bytes(raw);expected=json.loads(raw)
 def run(lane,op,count):
  x=subprocess.run([str((a.baseline/'resource-run').resolve()),'taskset','-c',str(cpu),str(lanes[lane]),op,str(count),str(f)],capture_output=True,timeout=120,check=True)
  return x,json.loads(x.stdout)
 for lane in lanes:assert run(lane,'check',1)[1]==expected,(name,lane)
 for op in ['parse','stringify']:
  _,cal=run('C',op,1 if len(raw)>1000000 else 100);n0=1 if len(raw)>1000000 else 100;count=max(1,min(1000000,int(n0*30000000/max(1,cal['elapsed_ns']))))
  for lane in lanes:run(lane,op,count)
  for rep in range(a.reps):
   order=list(lanes);random.Random(rep+813).shuffle(order)
   for lane in order:
    proc,v=run(lane,op,count);metrics=proc.stderr.decode().split('__RESOURCE__ ')[-1].split();samples.append({'corpus':name,'operation':op,'lane':lane,'rep':rep,'count':count,'ns':v['elapsed_ns']/count,'checksum':v['checksum'],'process_user_cpu_seconds':float(metrics[0]),'process_system_cpu_seconds':float(metrics[1]),'process_peak_rss_kib':int(metrics[2])})
  for lane in lanes:
   xs=[x['ns'] for x in samples if x['corpus']==name and x['operation']==op and x['lane']==lane];summary.append({'corpus':name,'bytes':len(raw),'operation':op,'lane':lane,'median_ns':statistics.median(xs),'min_ns':min(xs),'max_ns':max(xs)})
  print(name,op,[(x['lane'],round(x['median_ns']/1000,3)) for x in summary[-len(lanes):]],flush=True)
  (d/'results.json').write_text(json.dumps({'status':'PASS','completed_pairs':len(summary)//len(lanes),'reps':a.reps,'cpu':cpu,'binary_sha256':hashes,'input_sha256':{n:hashlib.sha256(b).hexdigest() for n,b in corpora.items()},'summary':summary,'samples':samples,'scope':'Strict/raw-number JSON profile. Timed operation excludes input loading; process resource metrics include it. Window lane isolates the temporal proof; candidate also admits character literals into Core. 100MB is a single ASCII string. Frozen binaries, randomized interleaving, pinned CPU.'},indent=2))
for n,x in lanes.items():assert hashlib.sha256(x.read_bytes()).hexdigest()==hashes[n]
with (d/'summary.csv').open('w') as f:w=csv.DictWriter(f,fieldnames=list(summary[0]));w.writeheader();w.writerows(summary)
