#!/usr/bin/env python3
import argparse,json,random,subprocess,time
from pathlib import Path
p=argparse.ArgumentParser();p.add_argument('--bin',type=Path,required=True);p.add_argument('--out',type=Path,required=True);a=p.parse_args();a.out.mkdir(parents=True,exist_ok=True);rng=random.Random(121028);cases=[]
original={'a':[0,1,2,3],'b':{'x':'hello','y':True},'a/b':7,'~key':8,'':9,'é':10}
for path in ['', '/a','/a/0','/a/3','/a/4','/a/-','/a/00','/a/+1','/a/-1','/a/999999999999999999999999','/b/x','/a~1b','/~0key','/','/é','/bad~','/bad~2','x','//x','/b/x/none']:
 cases.append(('get',dict(original=original,path=path)))
values=[None,True,False,0,1,-1,1.0,-0.0,'x',[1,2],{'a':1},{'b':2,'a':1}]
for x in values:
 for y in values:cases.append(('equal',dict(original=x,other=y)))
for op in ['add','remove','replace','test','copy','move','unknown']:
 for path in ['', '/a','/a/0','/a/4','/a/-','/a/00','/b/x','/b/z','/bad/x','/~0key']:
  item=dict(op=op,path=path,value=7,**{'from':'/a/0'});cases.append(('patch',dict(original=original,patch=[item])))
for i in range(300):
 patch=[dict(op=rng.choice(['add','remove','replace','test','copy','move']),path=rng.choice(['','/a/0','/a/2','/a/-','/b/x','/b/z','/new','/none/x']),value=rng.choice(values),**{'from':rng.choice(['','/a/0','/b/x','/none','/b'])}) for _ in range(rng.randrange(1,7))]
 cases.append(('patch',dict(original=original,patch=patch)))
for patch in [None,{},1,[None],[{}],[{'op':'add'}],[{'op':'add','path':1,'value':2}],[{'op':'replace','path':'/a'}],[{'op':'copy','path':'/a'}],[{'op':'move','path':'','from':''}]]:cases.append(('patch',dict(original=original,patch=patch)))
for x in values+[original]:
 for y in values+[{'a':None,'b':{'x':None,'z':2},'c':[1,2]}]:cases.append(('merge',dict(original=x,patch=y)))
for _ in range(200):
 x={str(i):rng.choice(values) for i in range(rng.randrange(8))};y={str(i):rng.choice(values) for i in range(rng.randrange(8))};cases.append(('merge',dict(original=x,patch=y)))
for mode in ['add','set','replace','remove']:
 for create in [False,True]:
  for path in ['', '/a/0','/a/4','/a/-','/a/00','/b/x','/b/z','/bad/x/y','/a/-/nested','/a/4/nested','/a/5/no','/b/x/no','/~0key','/a~1b','/bad~2']:
   cases.append((mode,dict(original=original,path=path,value={'new':[1,2]},create=create)))
raw=[('patch',b'{"original":{"a":1,"a":2},"patch":[{"op":"add","path":"/a","value":3}]}'),('patch',b'{"original":{"a":1,"a":2},"patch":[{"op":"replace","path":"/a","value":3}]}'),('merge',b'{"original":{"a":1,"a":2,"b":3},"patch":{"a":4,"a":5}}'),('equal',b'{"original":{"a":1,"a":2},"other":{"a":1,"a":2}}')]
f=a.out/'input.json';start=time.monotonic();fail=[];counts={}
for mode,data in cases+raw:
 f.write_bytes(data if isinstance(data,bytes) else json.dumps(data,separators=(',',':'),ensure_ascii=False).encode());outputs=[]
 for name in ['utilities-oracle','utilities']:
  q=subprocess.run([a.bin/name,mode,f],capture_output=True,timeout=10);outputs.append((q.returncode,q.stdout if q.returncode==0 else b''))
 counts[mode]=counts.get(mode,0)+1
 if outputs[0]!=outputs[1]:fail.append(dict(mode=mode,input=f.read_text(),oracle=[outputs[0][0],outputs[0][1].decode(errors='replace')],native=[outputs[1][0],outputs[1][1].decode(errors='replace')]))
result=dict(status='FAIL' if fail else 'PASS',cases=sum(counts.values()),by_feature=counts,failures=fail[:20],seconds=time.monotonic()-start,seed=121028)
(a.out/'results.json').write_text(json.dumps(result,indent=2));print(json.dumps(result,indent=2));raise SystemExit(bool(fail))
