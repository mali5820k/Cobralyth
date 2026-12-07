# SPDX-FileCopyrightText: 2022 Muhammad H. Ali (mali5820k)
# SPDX-License-Identifier: MIT
"""Direct binary32/binary64 decimal conversion against musl on identical complete tokens."""
import argparse
from decimal import Decimal
from fractions import Fraction
import hashlib
import json
import os
from pathlib import Path
import random
from statistics import median
import struct
import subprocess

ROOT = Path(__file__).resolve().parents[2]
UPSTREAM = ROOT / 'third-party/experimental/ffc'
REV = '7e85c6d11a0289d5eead7c1404de8203c52f8cf8'
LANES = ('ffc-f32', 'musl-f32', 'ffc-f64', 'musl-f64')

def sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()

def rational_bits(text, p, eb):
    value=Decimal(text); neg=value.is_signed(); f=abs(Fraction(value))
    sign=int(neg) << (p+eb-1); bias=2**(eb-1)-1
    if not f: return sign
    n,d=f.numerator,f.denominator
    e=n.bit_length()-d.bit_length()
    if n<<max(-e,0) < d<<max(e,0): e-=1
    exp=max(e,1-bias); shift=p-1-exp
    q,rem=divmod(n<<max(shift,0), d<<max(-shift,0))
    denom=d<<max(-shift,0)
    if 2*rem>denom or (2*rem==denom and q%2): q+=1
    if q==1<<p: q>>=1; exp+=1
    if exp>bias: return sign|((2**eb-1)<<(p-1))
    if q<1<<(p-1): return sign|q
    return sign|((exp+bias)<<(p-1))|(q-(1<<(p-1)))

def finite_text(f):
    n,d=f.numerator,f.denominator; k=d.bit_length()-1
    assert d==1<<k
    digits=str(abs(n)*5**k).zfill(k+1)
    return ('-' if n<0 else '')+(digits if not k else digits[:-k]+'.'+digits[-k:])

def edge_values():
    values=['0','-0','-0.000e+12','1e400','-1e999','1e-1200','-1e-999']
    for p,eb in ((24,8),(53,11)):
        bias=2**(eb-1)-1; step=Fraction(2)**(1-bias-(p-1))
        largest=(2**p-1)*Fraction(2)**(bias-p+1)
        least_normal=2**(p-1)*step
        for x in [step,step/2,least_normal,least_normal-step/2,largest,
                  largest+Fraction(2)**(bias-p),1+Fraction(1,2**p),2**p+1]:
            for delta in (0,step/4,-step/4):
                for sign in (1,-1): values.append(finite_text(sign*(x+delta)))
    return list(dict.fromkeys(values))

def ordinary(seed):
    rng=random.Random(seed); rows=[]
    for i in range(8192):
        width=rng.choice((1,2,3,4,6,9,13,17,19,24,32))
        digits=str(rng.randrange(10**(width-1),10**width))
        s=digits[:1]+('.'+digits[1:] if width>1 else '')
        if i%4!=0: s+='e'+str(rng.randint(-24,24))
        rows.append(('-' if rng.randrange(2) else '')+s)
    return rows

def tokens(p,rows):
    p.write_bytes(b''.join(struct.pack('<H',len(b))+b for s in rows for b in [s.encode()]))

def read_probe(app,corpus,mode):
    return [ln.split() for ln in subprocess.check_output([app,'probe',corpus,str(mode)],text=True).splitlines()]

def notices():
    licenses=[]
    for name in ('LICENSE-MIT','LICENSE-APACHE','LICENSE-BOOST'):
        p=UPSTREAM/name
        licenses.append(dict(path=str(p.relative_to(ROOT)),sha256=sha(p),text=p.read_text()))
    return dict(id='ffc-h',upstream='https://github.com/kolemannix/ffc.h',revision=REV,
                spdx='MIT OR Apache-2.0 OR BSL-1.0',
                credits=['Copyright (c) 2021 The fast_float authors',*(UPSTREAM/'AUTHORS').read_text().splitlines(),
                         'Contributors listed by the upstream header: '+', '.join((UPSTREAM/'CONTRIBUTORS').read_text().splitlines())],
                licenseFiles=licenses,vendoredFiles=[dict(path='third-party/experimental/ffc/'+n,sha256=sha(UPSTREAM/n)) for n in
                    ('ffc.h','AUTHORS','CONTRIBUTORS','LICENSE-APACHE','LICENSE-BOOST','LICENSE-MIT')],
                derivedComponents=[dict(path='third-party/experimental/ffc/ffc.h',relationship='unmodified upstream source',
                    scope='Amalgamated C implementation of fast_float, evaluated only as a benchmark control',layer='experimental numeric parsing'),
                    dict(path='experimental/float-parse/parse.c',relationship='independently written benchmark API client',
                    scope='Exercises upstream from_chars APIs and musl strtof/strtod; no translation into Kite or the Clyth library',layer='experiment only')])

def check_json(out):
    app=out/'json'; source=ROOT/'benchmarks/clyth/json/native.clyth'; ir=out/'json.ll'
    cli=(ROOT/'dist/clythc').resolve(strict=True)
    subprocess.run([cli,'build',source,'--emit-llvm',ir,'-o',app],check=True,cwd=ROOT)
    exact='[-0,-0.00,1.2300e+009,1e99999,1e-99999,'+'9'*300+']'
    cases=[('precise',exact,True),('leading-zero','[01]',False),('trailing-point','[1.]',False),
           ('nan','[NaN]',False),('zero-byte','[1\x002]',False),('exponent','[1e+]',False)]
    rows=[]
    for name,text,valid in cases:
        doc=out/(name+'.json');doc.write_bytes(text.encode())
        r=subprocess.run([app,'check','1',doc],capture_output=True)
        success=r.returncode==0 and r.stdout==text.encode()+b'\n'
        if (valid and not success) or (not valid and r.returncode==0):raise ValueError((name,r))
        rows.append(dict(case=name,exit=r.returncode,bytes=len(text),round_trip_exact=success))
    llvm=ir.read_text()
    result=dict(program=str(source.relative_to(ROOT)),compiler=str(cli.relative_to(ROOT)),
                sha256=sha(app),llvm_sha256=sha(ir),results=rows,
                parse_symbol_references={s:llvm.count('@'+s+'(') for s in
                    ('strtod','strtof','ffc_from_chars_double','ffc_from_chars_float')})
    (out/'json-semantics.json').write_text(json.dumps(result,indent=2)+'\n')

def check(out):
    app=out/'parse'; fs=ROOT/'experimental/float-parse/parse.c'; work=ROOT/'.build/clythc'
    env=os.environ|dict(TMPDIR=str(out/'tmp'),ZIG_GLOBAL_CACHE_DIR=str(work/'zig-global'),ZIG_LOCAL_CACHE_DIR=str(work/'zig-local'))
    argv=[ROOT/'scripts/zig-c.sh','-std=c11','-g0','-s','-I'+str(UPSTREAM),fs,'-o',app]
    subprocess.run(argv,check=True,env=env)
    subprocess.run([ROOT/'scripts/audit_no_gnu_abi.sh',app],check=True)
    entry=notices();(out/'external-entry.json').write_text(json.dumps(entry,indent=2)+'\n')
    sdk=(ROOT/'dist/clythc').resolve().parents[1]
    bundle=json.loads((sdk/'ExternalLicenses.json').read_text())
    toolchain=[r for r in bundle['components'] if r['id'] in ('zig','musl')]
    assert {r['id'] for r in toolchain}=={'zig','musl'}
    (out/'parse.licenses.json').write_text(json.dumps(dict(schemaVersion=1,
            components=sorted([entry,*toolchain],key=lambda r:r['id'])),indent=2)+'\n')
    edges=edge_values();rows=edges+ordinary(173)+ordinary(541); path=out/'correctness.bin';tokens(path,rows)
    output=read_probe(app,path,0); assert len(rows)==len(output)
    mismatches=[]
    for s,r in zip(rows,output):
        for j,p,eb in [(0,24,8),(3,53,11)]:
            bits=rational_bits(s,p,eb)
            for provider,col in (('ffc',j),('musl',j+6)):
                if int(r[col],16)!=bits or int(r[col+1])!=len(s):
                    mismatches.append(dict(provider=provider,format='f32' if p==24 else 'f64',token=s,
                                           expected_bits=hex(bits),actual_bits=r[col],consumed=int(r[col+1])))
                    observed_negative_underflow = (provider=='musl' and bits==1<<(p+eb-1)
                                                   and int(r[col],16)==0 and int(r[col+1])==len(s))
                    if s not in edges or not observed_negative_underflow: raise ValueError(mismatches[-1])
            exp=(bits>>(p-1))&((1<<eb)-1)
            if exp==(1<<eb)-1 or (bits&((1<<(p+eb-1))-1)==0 and Decimal(s)):
                assert int(r[j+2])==2,(s,p,r)
            else: assert int(r[j+2])==0,(s,p,r)
    contracts=['',' ','abc',' 42','+1.5','-0','0x1.8p2','1e+','1.5tail','4\x00.5',
               'inf','-infinity','NaN(payload)','1e999','1e-999','0.1','-0.1','1.000000059604644775390625',
               '1.00000000000000011102230246251565404236316680908203125']
    tests=out/'contract.bin';tokens(tests,contracts); modes={}
    for mode,name in enumerate(('nearest','upward','downward','towardzero')):
        observed=read_probe(app,tests,mode)
        assert len(observed)==len(contracts)
        modes[name]=dict(zip(contracts,observed))
    data=dict(schema='clyth.experimental-float-parse.v1',upstream_revision=REV,header_sha256=sha(UPSTREAM/'ffc.h'),
              toolchain=subprocess.check_output([ROOT/'scripts/zig-c.sh','--version'],env=env,text=True).splitlines()[0],
              compiler_flags=['-std=c11','-O2','-g0','-static','-s','x86_64-linux-musl'],binary_sha256=sha(app),
              corpus_sha256=sha(path),decimal_tokens=len(rows),target_formats=['binary32','binary64'],
              independent_oracle='Exact Fraction converted directly to each IEEE format using integer division and ties-to-even',
              distinct_boundaries=len(edges),oracle_mismatches=mismatches,per_row='ffc32 bits, bytes consumed, outcome; ffc64 same; musl32 bits, consumed, errno; musl64 same',
              contracts=modes)
    (out/'correctness.json').write_text(json.dumps(data,indent=2)+'\n')

def timed(out,cpu):
    os.sched_setaffinity(0,{cpu});app=out/'parse'
    data=json.loads((out/'correctness.json').read_text());assert data['binary_sha256']==sha(app)
    raw=[];summary=[]
    for seed in (173,541):
        rng=random.Random(seed);rows=ordinary(seed);f=out/f'timing-{seed}.bin';tokens(f,rows)
        for block in range(8):
            lanes=list(range(4));rng.shuffle(lanes)
            values={}
            for pos,lane in enumerate(lanes):
                obs=[list(map(int,l.split())) for l in subprocess.check_output([app,str(lane),f,'6'],text=True).splitlines()]
                assert len(obs)==6 and all(o[0]>0 and o[1]==obs[0][1] for o in obs)
                values[lane]=obs[0][1];raw.append(dict(seed=seed,block=block,position=pos,lane=LANES[lane],tokens=len(rows),
                        corpus_sha256=sha(f),ns=[x[0] for x in obs],checksum=obs[0][1]))
            assert values[0]==values[1] and values[2]==values[3]
        for k in (0,2):
            samples=[[median(r['ns'][1:])/len(rows) for r in raw if r['seed']==seed and r['lane']==LANES[j]] for j in (k,k+1)]
            summary.append(dict(seed=seed,format=LANES[k].split('-')[-1],ffc_ns=median(samples[0]),musl_ns=median(samples[1]),
                                paired_ffc_over_musl=median(a/b for a,b in zip(*samples))))
    (out/'timing.json').write_text(json.dumps(dict(raw=raw,summary=summary,cpu=cpu,blocks=8,discarded_warmup_per_process=1,
                                                 measured_per_process=5,source_sha256=sha(Path(__file__).with_name('parse.c'))),indent=2)+'\n')

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('action',choices=('check','time'));p.add_argument('--out',type=Path,default=ROOT/'.build/final-fundamentals/float-parse');p.add_argument('--cpu',type=int,default=min(os.sched_getaffinity(0)))
    a=p.parse_args();out=a.out.resolve();out.mkdir(parents=True,exist_ok=True);(out/'tmp').mkdir(exist_ok=True)
    if a.action=='check': check(out); check_json(out)
    else: timed(out,a.cpu)
