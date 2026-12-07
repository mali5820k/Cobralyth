#!/usr/bin/env python3
"""Classify emitted input structurally without treating LLVM text as a semantic proof."""
import argparse,re,json,collections,hashlib
from pathlib import Path
p=argparse.ArgumentParser();p.add_argument('directory',type=Path);p.add_argument('--log',type=Path);p.add_argument('--out',type=Path,required=True);a=p.parse_args();units=[];groups=collections.defaultdict(collections.Counter);largest=[]
for f in sorted(a.directory.glob('*.ll')):
 if f.name.endswith('.native.ll'):continue
 s=f.read_text();row={'unit':f.name,'bytes':f.stat().st_size,'sha256':hashlib.sha256(f.read_bytes()).hexdigest(),'instructions':len(re.findall(r'^  (?!;|\}|$)\S',s,re.M)),'functions':len(re.findall(r'^define ',s,re.M)),'pending_loads':len(re.findall(r'load ptr, ptr @clyth_exception_pending',s)),'cleanup_labels':len(re.findall(r'^exception\.cleanup[^\n]*:',s,re.M)),'scope_tail_labels':len(re.findall(r'^exception\.scope[^\n]*:',s,re.M)),'transfer_labels':len(re.findall(r'^exception\.transfer[^\n]*:',s,re.M)),'block_labels':len(re.findall(r'^[A-Za-z_.$][\w.$-]*:',s,re.M)),'null_guards':len(re.findall(r'^nullref\.fail[^\n]*:',s,re.M))};units.append(row)
 for m in re.finditer(r'^define [^\n]*@([^ (]+)[^\n]*\{\n.*?^\}',s,re.M|re.S):
  name=m[1];body=m[0];group='ordinary'
  for prefix in ['__clyth_exception_copy_','__clyth_exception_adopt_','__clyth_estate_cleanup_','__clyth_native_callback_']:
   if name.startswith(prefix):group=prefix;break
  if '__ctor' in name:group='constructor'
  if '__dtor' in name:group='destructor'
  groups[group]['bytes']+=len(body.encode());groups[group]['functions']+=1
  largest.append({'unit':f.name,'name':name,'bytes':len(body.encode()),'pending_loads':body.count('load ptr, ptr @clyth_exception_pending')})
summary={k:sum(r[k] for r in units) for k in ['bytes','instructions','functions','pending_loads','cleanup_labels','scope_tail_labels','transfer_labels','block_labels','null_guards']};result={'summary':summary,'groups':dict(groups),'largest_functions':sorted(largest,key=lambda x:-x['bytes'])[:35],'units':sorted(units,key=lambda x:-x['bytes'])}
if a.log:
 s=a.log.read_text();phases=collections.Counter()
 for phase,ns in re.findall(r'CLYTH_PHASE END (\S+) .*? (\d+)\n',s):phases[phase]+=int(ns)/1e9
 result['phase_seconds_nested_not_additive']=dict(phases)
 r=re.findall(r'__RESOURCE__ (.*)',s)
 if r:result['resources']=r[-1]
 tasks=[list(map(int,m)) for m in re.findall(r'CLYTH_BACKEND_TASK (\d+) (\d+) (\d+) (\d+)',s)];result['backend_tasks']=tasks
 if tasks:result['backend_tasks_summary']={'execution_span_seconds':(max(t[3] for t in tasks)-min(t[2] for t in tasks))/1e9,'sum_task_wall_seconds':sum(t[3]-t[2] for t in tasks)/1e9,'max_task_seconds':max(t[3]-t[2] for t in tasks)/1e9,'sum_queue_wait_seconds':sum(t[2]-t[1] for t in tasks)/1e9,'timestamp_fields':['unit','submitted_ns','started_ns','ended_ns']}
a.out.parent.mkdir(parents=True,exist_ok=True);a.out.write_text(json.dumps(result,indent=2));print(json.dumps({'summary':summary,'groups':dict(groups)},indent=2))
