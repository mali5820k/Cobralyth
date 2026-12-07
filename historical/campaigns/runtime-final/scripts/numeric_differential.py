#!/usr/bin/env python3
"""Exact yyjson type/payload/format comparison, deterministic seeded corpus."""
import argparse,decimal,json,math,random,struct,subprocess,time,hashlib
from pathlib import Path
p=argparse.ArgumentParser();p.add_argument('--bin',type=Path,required=True);p.add_argument('--out',type=Path,required=True);a=p.parse_args();a.out.mkdir(parents=True,exist_ok=True);rng=random.Random(120024);rows=[]
bits=[0,1,2,2**52-1,2**52,2**52+1,0x7fefffffffffffff,0x7ff0000000000000,0xfff0000000000000,0x7ff8000000000000]
for e in range(2047):
 for m in [0,1,2**52-1]:bits.append(e*2**52+m)
bits += [b|2**63 for b in bits[:6151]]
bits += [rng.getrandbits(64) for _ in range(100000)]
path=a.out/'bits.bin';path.write_bytes(b''.join(struct.pack('<Q',b) for b in bits))
def run(name,path):
 t=time.monotonic();q=subprocess.run([a.bin/name,path],capture_output=True,timeout=180);assert q.returncode==0,(name,q.returncode,q.stderr[:2000]);return q.stdout.splitlines(),time.monotonic()-t
x,t1=run('numeric-oracle',path);y,t2=run('numeric',path);assert len(x)==len(y)==len(bits)
bad=[(hex(bits[i]),u.decode(),v.decode()) for i,(u,v) in enumerate(zip(x,y)) if u!=v];assert not bad,bad[:30]
rows.append(dict(feature='shortest-f64',cases=len(bits),status='PASS',oracle_seconds=t1,native_seconds=t2,scope='End-to-end test process including allocation and line output, not a kernel benchmark.'))
numbers=['0','-0','0.0','-0.0','1.0','1e0','-9223372036854775808','-9223372036854775809','18446744073709551615','18446744073709551616','1e309','-1e309','1e-999999','0e999999999999','2.2250738585072014e-308','4.9406564584124654e-324','2.4703282292062327e-324','2.4703282292062328e-324','1.7976931348623157e308']
for i in range(20000):
 s=str(rng.randrange(1,10))+''.join(str(rng.randrange(10)) for _ in range(rng.choice([0,1,5,14,15,16,17,18,19,20,50,300,800,1200])))
 if rng.randrange(2):s=s[:1]+'.'+s[1:] if len(s)>1 else s+'.0'
 if rng.randrange(2):s+='e'+str(rng.randrange(-1500,1000))
 if rng.randrange(2):s='-'+s
 numbers.append(s)
with decimal.localcontext() as ctx:
 ctx.prec=2500
 for b in bits[:6151:7]+bits[-1000:]:
  b &= (1<<63)-1
  if b>=0x7fefffffffffffff:continue
  d=decimal.Decimal.from_float(struct.unpack('<d',struct.pack('<Q',b))[0]);n=decimal.Decimal.from_float(struct.unpack('<d',struct.pack('<Q',b+1))[0]);mid=(d+n)/2
  epsilon=decimal.Decimal(1).scaleb(mid.adjusted()-1300)
  for v in [mid-epsilon,mid,mid+epsilon]:numbers.append(str(v))
path=a.out/'decimals.txt';path.write_text('\n'.join(numbers)+'\n')
x,t1=run('parse-numeric-oracle',path);y,t2=run('parse-numeric',path);assert len(x)==len(y)==len(numbers)
bad=[(i,numbers[i],u.decode(),v.decode()) for i,(u,v) in enumerate(zip(x,y)) if u!=v];(a.out/'failures.json').write_text(json.dumps(bad[:20],indent=2));assert not bad,bad[:3]
rows.append(dict(feature='numeric-tags-bits-format',cases=len(numbers),status='PASS',oracle_seconds=t1,native_seconds=t2,includes='integer bounds, signs, subnormal/normal boundaries, exact midpoints and 1300-digit perturbations, overflow/underflow'))
(a.out/'results.json').write_text(json.dumps(dict(status='PASS',seed=120024,upstream_revision='8b4a38dc994a110abaec8a400615567bd996105f',rows=rows),indent=2));print(json.dumps(rows,indent=2))
