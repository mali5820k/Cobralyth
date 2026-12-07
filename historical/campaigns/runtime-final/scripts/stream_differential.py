#!/usr/bin/env python3
import argparse,json,random,subprocess,time
from pathlib import Path
p=argparse.ArgumentParser();p.add_argument('--bin',type=Path,required=True);p.add_argument('--out',type=Path,required=True);a=p.parse_args();a.out.mkdir(parents=True,exist_ok=True);rng=random.Random(121027)
cases=[b'',b' ',b'null',b'true',b'false',b'0',b'-0.0',b'1e2',b'1e-1000',b'1e400',b'[1,2,3]',b'{"a":["a\\u0000b","\\uD83D\\uDE00",1.234e-10]}',b'[',b'"\\uD800"',b'"\\x00"',b'[1,]',b'{"a":1,}',b'{"x":tru',b'1e',b'1e+',b'0.',b'truefalse',b'[1]garbage',b'"\xff"',b'"\xe2\x82"']
cases += [json.dumps({'x':['é😀漢','a\\"b',-1.23e-10,rng.randrange(-10**19,10**19),{'a':True}]},ensure_ascii=False).encode() for _ in range(40)]
cases += [b'['*d+b'0'+b']'*d for d in [20,100,1000]]
cases += [json.dumps([rng.randrange(1000) for _ in range(3000)]).encode(),json.dumps({'k'+str(i):i for i in range(2000)}).encode()]
count=0;start=time.monotonic();fail=[];f=a.out/'input.json'
for index,data in enumerate(cases):
 f.write_bytes(data)
 for flags in [0,32,128,15900]:
  clean=flags&162;q=subprocess.run([a.bin/'options-oracle',f,str(clean),'8'],capture_output=True,timeout=10);expected=(q.returncode,q.stdout if q.returncode==0 else b'')
  chunks=[1,2,3,4,5,7,13,64,4096] if len(data)<300 else [7,64,4096]
  for chunk in chunks:
   q=subprocess.run([a.bin/'stream',f,str(chunk),str(flags)],capture_output=True,timeout=20);actual=(q.returncode,q.stdout if q.returncode==0 else b'');count+=1
   if expected!=actual:fail.append(dict(index=index,chunk=chunk,flags=flags,input=data[:200].hex(),expected=[expected[0],expected[1][:200].hex()],actual=[actual[0],actual[1][:200].hex()],stderr=q.stderr.decode(errors='replace')))
result=dict(status='FAIL' if fail else 'PASS',cases=count,documents=len(cases),seed=121027,seconds=time.monotonic()-start,failures=fail[:20],scope='Final chunk-adapter acceptance/output against upstream strict reader after upstream incremental flag filtering. Split strings, escapes, Unicode, numbers, deep nesting; not a claim of identical early-error timing.')
(a.out/'results.json').write_text(json.dumps(result,indent=2));print(json.dumps(result,indent=2));raise SystemExit(bool(fail))
