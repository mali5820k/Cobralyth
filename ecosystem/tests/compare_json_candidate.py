#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2022 Muhammad H. Ali (mali5820k)
# SPDX-License-Identifier: MIT
import argparse,json,subprocess,os,random,statistics,hashlib
from pathlib import Path
p=argparse.ArgumentParser();p.add_argument('--baseline',type=Path,required=True);p.add_argument('--candidate',type=Path,required=True);p.add_argument('--c',type=Path,required=True);p.add_argument('--corpora',type=Path,required=True);p.add_argument('--out',type=Path,required=True);a=p.parse_args();cpu=str(min(os.sched_getaffinity(0)));lanes={'C':a.c.resolve(),'baseline':a.baseline.resolve(),'candidate':a.candidate.resolve()};rows=[];summary=[]
for corpus in ['tiny-config','rest','large-object','flat-array','number-heavy','unicode','escaped','100MB']:
 f=a.corpora.resolve()/(corpus+'.json');count=1 if corpus=='100MB' else 1000
 def run(exe,n):return json.loads(subprocess.run(['taskset','-c',cpu,str(exe),'parse',str(n),str(f)],check=True,capture_output=True).stdout)
 sample=run(lanes['C'],count);count=max(1,min(1000000,int(count*25000000/max(1,sample['elapsed_ns']))))
 for rep in range(7):
  order=list(lanes);random.Random(rep+718).shuffle(order)
  for name in order:
   result=run(lanes[name],count);rows.append({'corpus':corpus,'lane':name,'rep':rep,'count':count,'ns_per_op':result['elapsed_ns']/count})
 for name in lanes:
  values=[x['ns_per_op'] for x in rows if x['corpus']==corpus and x['lane']==name];summary.append({'corpus':corpus,'lane':name,'median_ns':statistics.median(values),'min_ns':min(values),'max_ns':max(values)})
 print(corpus,[(x['lane'],round(x['median_ns']/1000,3)) for x in summary[-3:]],flush=True)
a.out.write_text(json.dumps({'status':'PASS','operation':'parse','profile':'strict NUMBER_AS_RAW','cpu':cpu,'target_run_ns':25000000,'binary_sha256':{n:hashlib.sha256(p.read_bytes()).hexdigest() for n,p in lanes.items()},'summary':summary,'samples':rows},indent=2))
