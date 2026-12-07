#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2022 Muhammad H. Ali (mali5820k)
# SPDX-License-Identifier: MIT
"""Seeded grammar/Unicode/malformed differential test against pinned yyjson."""
import argparse, decimal, hashlib, json, random, subprocess, tempfile, time
from pathlib import Path
p=argparse.ArgumentParser();p.add_argument('--native',required=True,type=Path);p.add_argument('--native-arg',action='append',default=[]);p.add_argument('--oracle',required=True,type=Path);p.add_argument('--out',required=True,type=Path);p.add_argument('--random',type=int,default=500);a=p.parse_args()
r=random.Random(0xC171);start=time.monotonic()
cases=[b'',b' ',b'null',b'true',b'false',b'[]',b'{}',b'0',b'-0',b'1e400',b'1e-4000',b'184467440737095516160000',b'{"x":1,"x":2}',b'"a\\u0000b"',b'"\\uD83D\\uDE00"']
for s in ['[1,]','{"a":1,}','01','-01','1.','1e','1e+','[','{','[}','{"a" 1}','"\\uD800"','"\\uDC00"','"\\uD800\\u0000"','"\\x20"','"\\v"','truefalse','null 1','[1 2]','{"a":}','NaN','Infinity','+1','0x1','/*x*/1','"unterminated','"\\uZZZZ"']:
 cases.append(s.encode())
for b in [b'\x00',b'\x1f',b'\x80',b'\xc0\xaf',b'\xe0\x80\x80',b'\xed\xa0\x80',b'\xf0\x80\x80\x80',b'\xf4\x90\x80\x80',b'\xf5\x80\x80\x80',b'\xc2',b'\xe2\x82',b'\xff']:
 cases.append(b'"'+b+b'"')
strings=['','a','quote"slash\\','\x00\b\t\n\r\f','é漢字😀','x'*64,'\u2028\u2029']
def value(depth=0):
 kind=r.randrange(7 if depth<5 else 5)
 if kind==0:return None
 if kind==1:return bool(r.randrange(2))
 if kind==2:return r.randrange(-10**30,10**30)
 if kind==3:return r.uniform(-1e30,1e30)
 if kind==4:return r.choice(strings)
 if kind==5:return [value(depth+1) for _ in range(r.randrange(8))]
 return {str(i)+r.choice(strings):value(depth+1) for i in range(r.randrange(8))}
for i in range(a.random):
 b=json.dumps(value(),ensure_ascii=bool(i%2),separators=(',',':') if i%3 else None).encode();cases.append(b)
 if len(b)>2:
  cases.append(b[:r.randrange(1,len(b))]);at=r.randrange(len(b));cases.append(b[:at]+bytes([r.randrange(256)])+b[at+1:])
cases += [(b'['*n+b'0'+b']'*n) for n in [16,64,512,4096]]
cases += [('{' + ','.join('"k%d":%d'%(i,i) for i in range(n)) + '}').encode() for n in [256,512,2048]]
# Exercise every skip-table byte and all positions around the 16-byte boundary.
for position in range(33):
 for byte in range(256):cases.append(b'"'+b'x'*position+bytes([byte])+b'y'*17+b'"')
def parsed(b):return json.loads(b,parse_float=decimal.Decimal,object_pairs_hook=lambda x:('object',x))
failures=[];accepted=0;rejected=0
with tempfile.TemporaryDirectory() as tmp:
 path=Path(tmp)/'input.json'
 for i,b in enumerate(cases):
  path.write_bytes(b);runs=[subprocess.run([str(exe.resolve()),*args,str(path)],capture_output=True,timeout=15) for exe,args in [(a.oracle,[]),(a.native,a.native_arg)]]
  if runs[0].returncode==0:accepted+=1
  else:rejected+=1
  reason=''
  if runs[0].returncode!=runs[1].returncode:reason='acceptance/exit mismatch'
  elif runs[0].returncode==0:
   # Exact compact bytes usually match. Decimal/tree fallback permits equivalent escaping.
   if runs[0].stdout!=runs[1].stdout:
    try:
     if parsed(runs[0].stdout)!=parsed(runs[1].stdout):reason='document mismatch'
    except Exception as e:reason='output parse error: '+str(e)
  if reason:
   failures.append({'case':i,'input_hex':b.hex(),'reason':reason,'returncodes':[x.returncode for x in runs],'output':[x.stdout[:2000].decode(errors='replace') for x in runs],'stderr':[x.stderr[:1000].decode(errors='replace') for x in runs]})
   if len(failures)>=10:break
result={'status':'PASS' if not failures else 'FAIL','seed':'0xC171','profile':'strict JSON + YYJSON_READ_NUMBER_AS_RAW','cases':i+1,'accepted_by_upstream':accepted,'rejected_by_upstream':rejected,'failures':failures,'seconds':time.monotonic()-start,'binary_sha256':{str(x):hashlib.sha256(x.read_bytes()).hexdigest() for x in [a.oracle,a.native]}}
a.out.parent.mkdir(parents=True,exist_ok=True);a.out.write_text(json.dumps(result,indent=2));print(json.dumps(result,indent=2));raise SystemExit(bool(failures))
