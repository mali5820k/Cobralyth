from pathlib import Path
import json,collections,subprocess,bisect,argparse
p=argparse.ArgumentParser();p.add_argument('--executable',type=Path,required=True);p.add_argument('--log',type=Path,required=True);p.add_argument('--output',type=Path,required=True);args=p.parse_args();s=[]
for l in subprocess.check_output(['nm','-an',str(args.executable.resolve())],text=True).splitlines():
 a=l.split()
 if len(a)>=3 and a[1] in ['t','T']:s.append((int(a[0],16),a[2]))
s.sort();addresses=[v[0] for v in s]
def name(a):
 n=int(a,16);i=bisect.bisect_right(addresses,n)-1
 return s[i][1] if i>=0 else 'unknown'
e={};origin={};guards=[]
for l in args.log.read_text().splitlines():
 a=l.split()
 if not a:continue
 if a[0]=='OG_DIAG_ENTITY':e[a[1]]={'region':int(a[3]),'destructor':name(a[2])}
 if a[0]=='OG_DIAG_ORIGIN':origin[a[1]]=name(a[2])
 if a[0]=='OG_DIAG_GUARD':guards.append({'target':a[1],'source':a[2],'targetRegion':int(a[3]),'sourceRegion':int(a[4]),'site':name(a[6]),'slot':a[5]})
adj=collections.defaultdict(set);rev=collections.defaultdict(set);vertices={v['region'] for v in e.values()}
for g in guards:
 if g['sourceRegion']:adj[g['sourceRegion']].add(g['targetRegion']);rev[g['targetRegion']].add(g['sourceRegion'])
visited=set();order=[]
for v in vertices:
 if v in visited:continue
 stack=[(v,False)]
 while stack:
  a,done=stack.pop()
  if done:order.append(a);continue
  if a in visited:continue
  visited.add(a);stack.append((a,True));stack.extend((x,False) for x in adj[a] if x not in visited)
comp={};groups=[]
for v in reversed(order):
 if v in comp:continue
 i=len(groups);group=set();todo=[v]
 while todo:
  a=todo.pop()
  if a in comp:continue
  comp[a]=i;group.add(a);todo.extend(x for x in rev[a] if x not in comp)
 groups.append(group)
counts=collections.Counter(origin.values());sites=collections.Counter(g['site'] for g in guards);pairs=collections.Counter((origin.get(g['source'],'unknown'),origin.get(g['target'],'unknown')) for g in guards)
summ=[]
for i,group in enumerate(groups):
 entities=[a for a,v in e.items() if v['region'] in group];internal=[g for g in guards if g['sourceRegion'] in group and g['targetRegion'] in group]
 summ.append({'regions':len(group),'entities':len(entities),'edges':len(internal),'allocationSites':collections.Counter(origin.get(a,'unknown') for a in entities).most_common(12)})
x={'entities':len(e),'regions':len(vertices),'crossRegionEdges':len(guards),'allocationSites':counts.most_common(30),'borrowSites':sites.most_common(25),'pairs':[{'source':a,'target':b,'count':n} for (a,b),n in pairs.most_common(20)],'components':sorted(summ,key=lambda x:x['entities'],reverse=True)[:15]};args.output.write_text(json.dumps(x,indent=2));print(json.dumps(x,indent=2))
