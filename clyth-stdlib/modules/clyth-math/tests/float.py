# SPDX-FileCopyrightText: 2026 Muhammad H. Ali
# SPDX-License-Identifier: MIT
"""Deterministic host binary64 oracle. Ignore only NaN payload and sign."""
import itertools, math, random, struct, subprocess, sys, tempfile
from pathlib import Path
rng=random.Random(731808)
def bits(x):return int.from_bytes(struct.pack('>d',x),'big')
def as_double(x):return struct.unpack('>d',x.to_bytes(8,'big'))[0]
edges=[0,1,2,3,2**52-1,2**52,2**52+1,2**53-1,bits(0.1),bits(0.5),bits(1.0)-1,bits(1.0),bits(1.0)+1,bits(2**-53),bits(2**53),bits(math.inf)-1,bits(math.inf),bits(math.nan),bits(math.inf)+1]
edges += [i+2**63 for i in edges]
pairs=list(itertools.product(edges,repeat=2))
pairs.extend((rng.getrandbits(64),rng.getrandbits(64)) for _ in range(30000))
pairs.extend((rng.getrandbits(52),rng.getrandbits(52)) for _ in range(3000))
with tempfile.TemporaryDirectory(dir=Path.cwd()) as d:
    (Path(d)/'inputs.bin').write_bytes(b''.join(struct.pack('>QQ',a,b) for a,b in pairs))
    subprocess.run([Path(sys.argv[1]).resolve()],cwd=d,check=True,timeout=45)
    data=(Path(d)/'results.bin').read_bytes()
assert len(data)==50*len(pairs)
for (a,b),actual in zip(pairs,struct.iter_unpack('<6Q2B',data),strict=True):
    x,y=as_double(a),as_double(b)
    if y: quotient=x/y
    elif not x or math.isnan(x):quotient=math.nan
    else:quotient=as_double(bits(math.inf)|((a^b)&(1<<63)))
    expected=[bits(f) for f in [x+y,x-y,x*y,quotient,math.sqrt(x) if x>=0 else math.nan,float(a-2**64 if a>=2**63 else a)]]
    expected.extend([int(x==y),int(x<y)])
    for op,got,want in zip(['+','-','*','/','sqrt','fromInt','==','<'],actual,expected,strict=True):
        if got!=want and not (math.isnan(as_double(want)) and math.isnan(as_double(got))):
            raise AssertionError((op,hex(a),hex(b),hex(got),hex(want)))
print(len(pairs),'pairs,',8*len(pairs),'binary64 results agree. NaN payloads and signs ignored.')
