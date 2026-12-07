#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2022 Muhammad H. Ali (mali5820k)
# SPDX-License-Identifier: MIT
"""Pinned CPU collision control; no claim about GPU/window performance."""
import argparse,hashlib,json,os,random,statistics,subprocess
from pathlib import Path
p=argparse.ArgumentParser();p.add_argument('--controls',type=Path,required=True);p.add_argument('--resources',type=Path,required=True);p.add_argument('--out',type=Path,required=True);p.add_argument('--reps',type=int,default=9);a=p.parse_args();b=a.controls.resolve();cpu=min(os.sched_getaffinity(0));lanes={'upstream-c':(b/'raylib-c','ffi'),'clyth-ffi':(b/'raylib-native','ffi'),'native-port':(b/'raylib-native','native'),'raw-clyth':(b/'raylib-native','raw')};samples=[]
def run(lane,n):
 exe,mode=lanes[lane];x=subprocess.run([a.resources.resolve(),'taskset','-c',str(cpu),exe,mode,str(n)],capture_output=True,check=True,timeout=60);d=json.loads(x.stdout);stats=x.stderr.decode().split('__RESOURCE__ ')[-1].split();d.update(process_user_cpu_seconds=float(stats[0]),process_system_cpu_seconds=float(stats[1]),peak_rss_kib=int(stats[2]));return d
count=10000000
for lane in lanes:run(lane,count)
for rep in range(a.reps):
 order=list(lanes);random.Random(rep+293).shuffle(order)
 for lane in order:
  d=run(lane,count);assert d['checksum']==count//4,(lane,d);d.update(lane=lane,rep=rep,ns_per_op=d['elapsed_ns']/count);samples.append(d)
summary=[{'lane':lane,'median_ns':statistics.median(x['ns_per_op'] for x in samples if x['lane']==lane),'peak_rss_kib':max(x['peak_rss_kib'] for x in samples if x['lane']==lane)} for lane in lanes]
result={'status':'PASS','profile':'CheckCollisionPointRec; exact upstream C function, matching coordinates and rectangle','cpu':cpu,'iterations':count,'repetitions':a.reps,'production':'Core ON O2 LTO OFF MECC ON','limits':'CPU geometry subset only; no window/GPU. C/FFI control calls separate C object; raw Clyth bypasses record API. Whole-process RSS/CPU includes setup.','binary_sha256':{k:hashlib.sha256(v[0].read_bytes()).hexdigest() for k,v in lanes.items()},'binary_bytes':{k:v[0].stat().st_size for k,v in lanes.items()},'summary':summary,'samples':samples};a.out.write_text(json.dumps(result,indent=2));print(json.dumps(summary,indent=2))
