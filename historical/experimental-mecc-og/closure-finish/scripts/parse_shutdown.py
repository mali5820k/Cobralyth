#!/usr/bin/env python3
import argparse,subprocess,bisect,collections,json
from pathlib import Path
p=argparse.ArgumentParser();p.add_argument('--exe',type=Path,required=True);p.add_argument('--log',type=Path,required=True);p.add_argument('--output',type=Path,required=True);a=p.parse_args()
syms=[]
for l in subprocess.check_output(['nm','-an',str(a.exe)],text=True).splitlines():
 s=l.split()
 if len(s)>=3 and s[1] in ('t','T'):syms.append((int(s[0],16),s[2]))
syms.sort();addresses=[s[0] for s in syms]
def symbol(v):
 if v=='0':return 'null'
 try:n=int(v,16)
 except ValueError:return 'unknown'
 i=bisect.bisect_right(addresses,n)-1
 return syms[i][1] if i>=0 else 'unknown'
entities={};edges=[]
for l in a.log.read_text().splitlines():
 s=l.split()
 if not s:continue
 if s[0]=='OG_DIAG_ENTITY':entities[s[1]]=dict(destructor=symbol(s[2]),region=s[3],owner=s[4],destructorDone=s[5])
 if s[0]=='OG_DIAG_GUARD':edges.append(s[1:])
roots=[];pairs=collections.Counter()
for target,source,tr,sr,slot,site,foreign in edges:
 td=entities.get(target,{}).get('destructor','unknown');sd=entities.get(source,{}).get('destructor','external')
 pairs[(sd,td)]+=1
 if source=='0':roots.append(dict(target=target,targetDestructor=td,slot=slot,site=site,caller=symbol(site),foreign=foreign=='1'))
result=dict(entities=len(entities),crossRegionGuards=len(edges),externalRoots=len(roots),rootCallers=dict(collections.Counter(x['caller'] for x in roots)),rootTargets=dict(collections.Counter(x['targetDestructor'] for x in roots)),roots=roots,topCrossRegionTypes=[dict(source=s,target=t,count=n) for (s,t),n in pairs.most_common(30)])
a.output.write_text(json.dumps(result,indent=2)+'\n');print(json.dumps({k:result[k] for k in ['entities','crossRegionGuards','externalRoots','rootCallers','rootTargets','topCrossRegionTypes']},indent=2))
