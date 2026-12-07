#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2022 Muhammad H. Ali (mali5820k)
# SPDX-License-Identifier: MIT
"""Matched flags, frozen binaries, pinned interleaved three-lane measurement."""
import argparse,csv,hashlib,json,os,random,statistics,subprocess,time
from pathlib import Path
p=argparse.ArgumentParser();p.add_argument('--controls',type=Path,required=True);p.add_argument('--out',type=Path,required=True);p.add_argument('--reps',type=int,default=7);a=p.parse_args();out=a.out.resolve();out.mkdir(parents=True,exist_ok=True)
corpora={'tiny-config':{'enabled':True,'name':'Clyth','n':42},'rest':{'users':[{'id':i,'name':'User '+str(i),'active':True} for i in range(50)]},'large-object':{'key'+str(i):i for i in range(2048)},'flat-array':list(range(1000)),'number-heavy':[i*1.125e-12 for i in range(1000)],'unicode':{'text':'é漢字😀'*1000},'escaped':{'text':'\n\t"\\\x00'*1000}}
files={}
for name,obj in corpora.items():
 b=json.dumps(obj,ensure_ascii=False,separators=(',',':')).encode();f=out/(name+'.json');f.write_bytes(b);files[name]=f
f=out/'100MB.json';f.write_bytes(b'{"text":"'+b'x'*100_000_000+b'"}');files['100MB']=f
lanes={n:(a.controls/n).resolve() for n in ['yyjson-c','yyjson-ffi','yyjson-native','yyjson-native-borrowed']};cpu=min(os.sched_getaffinity(0));hashes={n:hashlib.sha256(p.read_bytes()).hexdigest() for n,p in lanes.items()}
def run(exe,op,count,file):
 return subprocess.run([str((a.controls/'resource-run').resolve()),'taskset','-c',str(cpu),str(exe),op,str(count),str(file)],capture_output=True,timeout=120,check=True)
rows=[];summary=[];start=time.monotonic()
for name,file in files.items():
 size=file.stat().st_size;count=1 if name=='100MB' else max(10,min(2000,1_000_000//size))
 expected=json.loads(file.read_bytes())
 for lane,exe in lanes.items():assert json.loads(run(exe,'check',1,file).stdout)==expected,(name,lane)
 for op in ['parse','stringify']:
  calibration=json.loads(run(lanes['yyjson-c'],op,count,file).stdout);count=max(1,min(1000000,int(count*25000000/max(1,calibration['elapsed_ns']))))
  for exe in lanes.values():run(exe,op,count,file)
  for rep in range(a.reps):
   order=list(lanes);random.Random(rep+917).shuffle(order)
   for lane in order:
    proc=run(lanes[lane],op,count,file);d=json.loads(proc.stdout);metrics=proc.stderr.decode().split('__RESOURCE__ ')[-1].split();user_cpu,system_cpu,peak_rss=float(metrics[0]),float(metrics[1]),int(metrics[2])
    rows.append({'corpus':name,'bytes':size,'operation':op,'lane':lane,'rep':rep,'iterations':count,'ns_per_op':d['elapsed_ns']/count,'checksum':d['checksum'],'process_user_cpu_seconds':user_cpu,'process_system_cpu_seconds':system_cpu,'process_peak_rss_kib':peak_rss})
  for lane in lanes:
   xs=[r['ns_per_op'] for r in rows if r['corpus']==name and r['operation']==op and r['lane']==lane]
   summary.append({'corpus':name,'bytes':size,'operation':op,'lane':lane,'median_ns':statistics.median(xs),'min_ns':min(xs),'max_ns':max(xs)})
  print(name,op,[(x['lane'],round(x['median_ns']/1000,2)) for x in summary[-4:]],flush=True)
result={'status':'PASS','profile':'strict JSON NUMBER_AS_RAW for all lanes','cpu':cpu,'repetitions':a.reps,'elapsed_seconds':time.monotonic()-start,'binary_sha256':hashes,'binary_bytes':{n:p.stat().st_size for n,p in lanes.items()},'corpus_sha256':{n:hashlib.sha256(p.read_bytes()).hexdigest() for n,p in files.items()},'summary':summary,'samples':rows,'api':'native is value API; native-borrowed uses JSON.parse(&input) and yy_write_into; both preserve caller input; previous output freed before each write, last output freed after timed loop','limits':'CPU and RSS cover the whole process including file loading; operation timer excludes loading. Allocator counters not collected. 100MB is one ASCII string, not an object-heavy corpus. Strict/raw-number subset, no default double-conversion parity claim'}
for n,p in lanes.items():assert hashlib.sha256(p.read_bytes()).hexdigest()==hashes[n]
(out/'results.json').write_text(json.dumps(result,indent=2))
with (out/'summary.csv').open('w') as f:w=csv.DictWriter(f,fieldnames=list(summary[0]));w.writeheader();w.writerows(summary)
print('MEASUREMENTS PASS',flush=True)
