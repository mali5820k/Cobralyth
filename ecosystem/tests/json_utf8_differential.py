#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2022 Muhammad H. Ali (mali5820k)
# SPDX-License-Identifier: MIT
"""Every Unicode scalar plus malformed UTF-8 boundary triples/quads, against upstream."""
import argparse,hashlib,json,subprocess,tempfile,time
from pathlib import Path
p=argparse.ArgumentParser();p.add_argument('--native',type=Path,required=True);p.add_argument('--oracle',type=Path,required=True);p.add_argument('--out',type=Path,required=True);a=p.parse_args();start=time.monotonic();cases=[]
# All non-ASCII Unicode scalars in one valid JSON string, including plane boundaries.
text=''.join(chr(n) for n in range(128,0x110000) if not 0xd800<=n<=0xdfff)
cases.append(('all-scalars',('"'+text+'"').encode()));scalars=len(text);del text
edges=[0,0x7f,0x80,0x8f,0x90,0x9f,0xa0,0xbf,0xc0,0xff]
for lead in range(0xc0,0x100):
 for second in range(256):
  if lead<0xe0:seq=bytes([lead,second])
  elif lead<0xf0:seq=bytes([lead,second,0x80])
  else:seq=bytes([lead,second,0x80,0x80])
  cases.append(('lead-second',b'"'+seq+b'"'))
for n in range(256):
 for seq in [bytes([0xe1,0x80,n]),bytes([0xf1,0x80,n,0x80]),bytes([0xf1,0x80,0x80,n])]:
  cases.append(('continuation',b'"'+seq+b'"'))
for seq in [b'\xc2\x80',b'\xe0\xa0\x80',b'\xed\x9f\xbf',b'\xf0\x90\x80\x80',b'\xf4\x8f\xbf\xbf']:
 for cut in range(1,len(seq)):
  for padding in [0,15,16,31]:cases.append(('truncated',b'"'+b'x'*padding+seq[:cut]+b'"'))
fail=[];accepted=0
with tempfile.TemporaryDirectory() as td:
 f=Path(td)/'input.json'
 for i,(name,data) in enumerate(cases):
  f.write_bytes(data);runs=[subprocess.run([x.resolve(),f],capture_output=True,timeout=20) for x in [a.oracle,a.native]]
  accepted+=runs[0].returncode==0
  mismatch=runs[0].returncode!=runs[1].returncode
  if not mismatch and runs[0].returncode==0:mismatch=json.loads(runs[0].stdout)!=json.loads(runs[1].stdout)
  if mismatch:fail.append({'case':i,'kind':name,'input_hex':data[:200].hex(),'exit_codes':[x.returncode for x in runs]});break
result={'status':'PASS' if not fail else 'FAIL','cases':i+1,'all_valid_non_ascii_scalars':scalars,'accepted':accepted,'failures':fail,'seconds':time.monotonic()-start,'binary_sha256':{str(x):hashlib.sha256(x.read_bytes()).hexdigest() for x in [a.native,a.oracle]}};a.out.write_text(json.dumps(result,indent=2));print(json.dumps(result,indent=2));raise SystemExit(bool(fail))
