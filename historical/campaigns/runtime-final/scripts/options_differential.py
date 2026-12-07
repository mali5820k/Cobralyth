#!/usr/bin/env python3
import argparse,json,random,subprocess,time,collections
from pathlib import Path
p=argparse.ArgumentParser();p.add_argument('--bin',type=Path,required=True);p.add_argument('--out',type=Path,required=True);a=p.parse_args();a.out.mkdir(parents=True,exist_ok=True);cases=[];rng=random.Random(121025)
def add(data,flags,writer=0,feature='strict'):
 if isinstance(data,str):data=data.encode()
 cases.append((data,flags,writer,feature))
for n in ['0','-0','0.0','-0.0','1.0','1e2','0.1','1e-6','1e-7','1e20','1e21','18446744073709551615','18446744073709551616','-9223372036854775809','1e400','1e-400','0e9999999999999999999']:
 for flags in [0,32,128,16,160,48]:
  for wf in [0,8,16,128,268435456,4026531840,134217728]:add('['+n+']',flags,wf,'numeric')
for x in ['//hi\n[1,2]','[1,/*hi*/2]','{/*\xff*/"a":1}','/*x*/true/*x*/','[1,//a\n2,]','/*unclosed','/','/*/','[1,/*]','true//tail','// tail','[1/*x*/,2]']:
 for flags in [0,8,4,12,15900]:add(x,flags,0,'comments')
for x in ['[1,]','{"a":1,}','[,]','{,}','[1,,]','{"a":1,,}','[]','{}']:
 for flags in [0,4,15900]:add(x,flags,1,'trailing')
for x in ['+1','-0x1','0xFF','0x10000000000000000','-0x8000000000000001','.2','-.0','1.','1.e2','00','+01','0x','0xg','0x00','0x00000000000000000','Infinity','-Infinity','NaN','-nAn','Inf','infi','+Inf','nan']:
 for flags in [0,16,32,512,528,560,656,15900]:
  for wf in [0,8,16]:add(x,flags,wf,'extended-number')
for x in ['"a\\q"','"\\a\\e\\v\\?"','"\\0"','"\\00"','"\\08"','"\\1"','"\\x00\\xFF"','"\\xA"','"\\uD800"',"'a\\'b'", "'a\"b'",'"a\\\nb"','"a\\\r\nb"','"a\\\u2028b"', '"a\\é"','"\\\t"']:
 for flags in [0,1024,4096,5120,64,15900]:
  for wf in [0,1,2,4,64,128]:add(x,flags,wf,'strings')
for space in ['\v','\f','\u00a0','\u1680','\u2000','\u200a','\u2028','\u2029','\u202f','\u205f','\u3000','\ufeff','\u180e','\u0085']:
 for flags in [0,256,2048,15900]:add(space+'[1,'+space+'2]'+space,flags,0,'whitespace')
for x in ['{a:1,b:2}','{abc123:0}','{123:0}','{_a:1,$b:2}','{é:1}','{😀:1}','{a\\u0062:1}','{\\u0030:1}','{\\u0020:1}','{a\\x20:1}','{a-b:0}','{a\u00a0:1}','{a\\:0}','{a\\uD800:1}']:
 for flags in [0,8192,10240,15900]:add(x,flags,0,'keys')
for x in ['1 2','truefalse','[1]garbage','[1]/*oops','"a"x','1e','1e+','1.','01','0x1','NaNx','  1  xx']:
 for flags in [0,2,34,18,15902]:add(x,flags,8,'stop')
for raw in [b'\xff',b'\xc0\x80',b'\xed\xa0\x80',b'\xe2\x82',b'\xf4\x90\x80\x80']:
 for flags in [0,64]:
  for wf in [0,2,32,34]:add(b'["'+raw+b'"]',flags,wf,'invalid-unicode')
for _ in range(80):
 value={'name':''.join(rng.choice(['x','é','漢','😀','\n','\x00','/','"']) for _ in range(8)),'list':[rng.randrange(-10**20,10**20),rng.random(),True,None,{}]}
 data=json.dumps(value,ensure_ascii=False)
 for wf in [0,1,2,4,64,65,128,67,130,268435456,134217728]:add(data,0,wf,'writer')
fail=[];counts=collections.Counter();probe=a.out/'input.json';start=time.monotonic()
for i,(data,flags,wf,feature) in enumerate(cases):
 probe.write_bytes(data);out=[]
 for name in ['options-oracle','options']:
  q=subprocess.run([a.bin/name,probe,str(flags),str(wf)],capture_output=True,timeout=10);out.append((q.returncode,q.stdout if q.returncode==0 else b''))
 if out[0]!=out[1]:fail.append(dict(index=i,feature=feature,input=data.hex(),read_flags=flags,write_flags=wf,oracle=[out[0][0],out[0][1].hex()],native=[out[1][0],out[1][1].hex()]));
 counts[feature]+=1
 if len(fail)>=40:break
(a.out/'failures.json').write_text(json.dumps(fail,indent=2));result=dict(status='FAIL' if fail else 'PASS',cases=sum(counts.values()),by_feature=dict(counts),failures=len(fail),seconds=time.monotonic()-start,seed=121025);(a.out/'results.json').write_text(json.dumps(result,indent=2));print(json.dumps(result));print(json.dumps(fail[:5],indent=2));raise SystemExit(bool(fail))
