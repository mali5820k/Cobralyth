#!/usr/bin/env python3
"""Direct upstream incremental API: exact completion exposure and result."""
import argparse,json,random,subprocess,time
from pathlib import Path
p=argparse.ArgumentParser();p.add_argument('--bin',type=Path,required=True);p.add_argument('--out',type=Path,required=True);a=p.parse_args();a.out.mkdir(parents=True,exist_ok=True);rng=random.Random(121029)
cases=[b'',b' ',b'null',b'true',b'false',b'0',b'-0.0',b'1e2',b'1e-1000',b'1e400',b'[1,2,3]',b'{"a":["a\\u0000b","\\uD83D\\uDE00",1.234e-10]}',b'[',b'"\\uD800"',b'"\\x00"',b'[1,]',b'{"a":1,}',b'{"x":tru',b'1e',b'1e+',b'0.',b'truefalse',b'[1]garbage',b'"\xff"',b'"\xe2\x82"']
cases += [json.dumps({'x':['é😀漢','a\\"b',-1.23e-10,rng.randrange(-10**19,10**19),{'a':True}]},ensure_ascii=False).encode() for _ in range(40)]
cases += [b'['*d+b'0'+b']'*d for d in [20,100,1000]]
cases += [json.dumps([rng.randrange(1000) for _ in range(3000)]).encode(),json.dumps({'k'+str(i):i for i in range(2000)}).encode(),b'['+b'1'*1025+b']']
count=0;start=time.monotonic();fail=[];f=a.out/'input.json'
for index,data in enumerate(cases):
 f.write_bytes(data)
 for flags in [0,1,2,32,128,15900]:
  for chunk in ([1,2,3,4,5,7,13,64,4096] if len(data)<300 else [7,64,4096]):
   outputs=[]
   for name in ['incremental-oracle','incremental']:
    q=subprocess.run([a.bin/name,f,str(chunk),str(flags)],capture_output=True,timeout=20);outputs.append((q.returncode,q.stdout if q.returncode==0 else b''))
   count+=1
   if outputs[0]!=outputs[1]:fail.append(dict(index=index,chunk=chunk,flags=flags,input=data[:200].hex(),oracle=[outputs[0][0],outputs[0][1][:200].decode(errors='replace')],native=[outputs[1][0],outputs[1][1][:200].decode(errors='replace')]))
result=dict(status='FAIL' if fail else 'PASS',cases=count,documents=len(cases),seed=121029,seconds=time.monotonic()-start,failures=fail[:30],failure_count=len(fail),scope='Exact completion exposure length and output against yyjson_incr_new/read; error message/position spelling is not compared.')
(a.out/'results.json').write_text(json.dumps(result,indent=2));print(json.dumps(result,indent=2));raise SystemExit(bool(fail))
