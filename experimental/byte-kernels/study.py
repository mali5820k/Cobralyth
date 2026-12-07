# SPDX-FileCopyrightText: 2022 Muhammad H. Ali (mali5820k)
# SPDX-License-Identifier: MIT AND Apache-2.0
# SPDX-FileCopyrightText: Ash Vardanian and StringZilla contributors. See the original CITATION.cff, DOI 10.5281/zenodo.21472333.
# Provenance (stringzilla): Additional midpoint comparison after endpoint filter, inspired by sz_find_haswell; checked whole-span confirmation retained
# See ExternalLicenses.json for revisions, original notices and license texts.
"""Build pinned StringZilla and SDK kernels, check page ends, then run the focused comparison."""
import argparse
import gzip
import hashlib
import json
import os
from pathlib import Path
import platform
import random
import re
import statistics
import subprocess
import time

HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[1]
WORK=ROOT/'.build/final-fundamentals/bytes'
SZ=ROOT/'.build/final-fundamentals/StringZilla'
REV='3cd0f9bcab97912dd36ca4ca4253f1f46b33ef8e'
OPS=['find-byte','substring','equal','lexicographic-order','copy','fill']
ABI='define i64 @kite_find(ptr %hay,i64 %n,ptr %pattern,i64 %m) {\nentry:\n  %start = add i64 0,0\n'

def digest(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()

def companion(binary,sdk,lane):
    base=json.loads((sdk/'ExternalLicenses.json').read_bytes())
    components=[entry for entry in base['components'] if entry['id'] in ('musl','zig')]
    if lane.startswith('sz-') or lane in ('kite-blocks','kite-three','kite-picked'):
        registry=json.loads((ROOT/'ExternalLicenses.json').read_bytes())
        sz=next(entry for entry in registry['components'] if entry['id']=='stringzilla')
        for notice in sz['licenseFiles']:
            if digest(ROOT/notice['path'])!=notice['sha256']:raise ValueError(notice['path'])
        components.append({key:sz[key] for key in ('id','upstream','revision','spdx','credits','sourceHeaderNotices','licenseFiles')})
    binary.with_name(binary.name+'.licenses.json').write_text(json.dumps(dict(schemaVersion=1,components=components),indent=2)+'\n')

def extract_ir(ir,lane):
    candidate=lane!="kite"
    def function(name):
        return re.search(r'^define internal [^\n]* @'+re.escape(name)+r'\([^\n]*\n.*?^\}',ir,re.M|re.DOTALL)[0]
    equal=function('text.equal.bytes').replace('define internal i1 @text.equal.bytes','define i1 @kite_equal')
    find=function('text.find.window')
    find=ABI+find[find.index('  %limit = '):]
    find=re.sub(r'^  %(hay|pattern) = call ptr @text.bytes[^\n]*\n','',find,flags=re.M)
    find=find.replace('@text.equal.bytes','@kite_equal')
    if candidate:
        equal=equal.replace('%cmp = call i32 @memcmp(ptr %a,ptr %b,i64 %len)\n  %equal = icmp eq i32 %cmp,0','%equal = call i1 @bytes.equal.long(ptr %a,ptr %b,i64 %len)')
    if lane in ('kite-three','kite-picked'):
        # Adapt StringZilla's third fingerprint to the staged endpoint filter.
        # Compare the midpoint only for otherwise viable, nontrivial candidates.
        assert 'endpoints:' in find
        find=find.replace('  %lastgroup =', '  %middle = lshr i64 %m,1\n  %mp = getelementptr i8,ptr %pattern,i64 %middle\n  %mb = load i8,ptr %mp,align 1\n  %one = insertelement <32 x i8> poison,i8 %mb,i32 0\n  %ms = shufflevector <32 x i8> %one,<32 x i8> poison,<32 x i32> zeroinitializer\n  %lastgroup =')
        find=find.replace('  br label %test\ntest:', '''  %usable = icmp ne i32 %mask,0
  %longer = icmp ugt i64 %m,2
  %screen = and i1 %usable,%longer
  br i1 %screen,label %middleprobe,label %test
middleprobe:
  %mm = getelementptr i8,ptr %a,i64 %middle
  %vm = load <32 x i8>,ptr %mm,align 1
  %mc = icmp eq <32 x i8> %vm,%ms
  %midbits = bitcast <32 x i1> %mc to i32
  %filtered = and i32 %midbits,%mask
  br label %test
test:''').replace('[%mask,%endpoints],[%left,%reject]','[%mask,%endpoints],[%filtered,%middleprobe],[%left,%reject]')
    if lane=='kite-picked':
        find=find.replace('  %lastgroup =','  %endsSame = icmp eq i8 %first,%last\n  %interesting = icmp ne i8 %mb,%first\n  %collision = and i1 %endsSame,%interesting\n  %lastgroup =')
        find=find.replace('%screen = and i1 %usable,%longer', '%worth = and i1 %longer,%collision\n  %screen = and i1 %usable,%worth')
    byte='@bytes.first' if candidate and lane!='kite-picked' else '@memchr' 
    public_byte='define ptr @kite_byte(ptr %a,i32 %c,i64 %n) {\n  %r = call ptr '+byte+'(ptr %a,i32 %c,i64 %n)\n  ret ptr %r\n}\n'
    decl='declare ptr @memchr(ptr,i32,i64)\ndeclare i32 @memcmp(ptr,ptr,i64)\ndeclare i1 @llvm.is.constant.i64(i64)\ndeclare i32 @llvm.cttz.i32(i32,i1 immarg)\n'
    fill='declare void @llvm.memset.p0.i64(ptr,i8,i64,i1 immarg)\n'+(HERE/'fill.ll').read_text().replace('define internal void @bytes.fill','define void @kite_fill') if lane=='kite-picked' else ''
    return '\n'.join([fill,decl,equal,find,public_byte,(HERE/'blocks.ll').read_text() if candidate else ''])

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('stage',choices=['prepare','measure']);p.add_argument('--ir',type=Path)
    p.add_argument('--out',type=Path,default=WORK/'results');p.add_argument('--sdk',type=Path,default=ROOT/'dist/clythc')
    a=p.parse_args()
    WORK.mkdir(exist_ok=True,parents=True); (WORK/'tmp').mkdir(exist_ok=True)
    env=os.environ|dict(TMPDIR=str(WORK/'tmp'),ZIG_GLOBAL_CACHE_DIR=str(ROOT/'.build/clythc/zig-global'),ZIG_LOCAL_CACHE_DIR=str(ROOT/'.build/clythc/zig-local'))
    sdk=a.sdk.resolve(strict=True).parents[1];cc=sdk/'libexec/zig-c.sh'
    def run(*cmd,**kwargs):
        return subprocess.run(cmd,env=env,cwd=WORK,check=True,capture_output=True,text=True,**kwargs).stdout
    lanes=['musl','sz-serial','kite','kite-blocks','kite-three','kite-picked']
    flags=Path('/proc/cpuinfo').read_text().split('flags',1)[1].splitlines()[0].split()
    if all(x in flags for x in ['avx2','bmi1','bmi2']): lanes+=['sz-haswell']
    if a.stage=='prepare':
        if run('git','-C',SZ,'rev-parse','HEAD').strip()!=REV or run('git','-C',SZ,'status','--porcelain'):raise ValueError('expected pristine StringZilla v5.3.2')
        if not a.ir: a.ir=HERE/'window-input.ll'
        meta=dict(sdk=sdk.name,ir_sha256=digest(a.ir),upstream=REV,flags='SDK zig cc -O2 -static x86_64-linux-musl, upstream Haswell kernel opt-in only',gates={},binary={})
        run(cc,'-c',HERE/'workload.c','-o',WORK/'driver.o')
        for lane in lanes:
            args=[]
            if lane.startswith('sz-'):args+=['-I'+str(SZ/'include'),'-DSERIAL' if lane=='sz-serial' else '-DAVX2','-DSZ_USE_HASWELL='+str(int(lane=='sz-haswell'))]
            if lane.startswith('kite'):
                stub=WORK/(lane+'.ll');stub.write_text(extract_ir(a.ir.read_text(),lane))
                args+=['-DKITE',stub]
                if lane=='kite-picked': args+=['-DPICKED']
            obj=WORK/lane
            run(cc,HERE/'kernels.c',*args,WORK/'driver.o','-o',obj)
            companion(obj,sdk,lane)
            meta['gates'][lane]=int(run(obj,'check'))
            meta['binary'][lane]=digest(obj)
        (WORK/'build.json').write_text(json.dumps(meta,indent=2)+'\n')
        return
    cpu=min(os.sched_getaffinity(0));os.sched_setaffinity(0,{cpu})
    a.out.mkdir(parents=True,exist_ok=False)
    rows=[]; summaries=[];start=time.monotonic()
    for seed in [173,541]:
        rng=random.Random(seed)
        for n in (4,22,63,257,4096):
            for op in range(6):
                scenes=range(3 if op==1 else 2 if op<4 else 1)
                for scene in scenes:
                    m=min(11,n) if scene!=2 else min(n,19)
                    loops=max(2048,min(65536,262144//n))
                    med={lane:[] for lane in lanes}
                    for block in range(5):
                        visit=lanes.copy();rng.shuffle(visit)
                        checksums=None
                        for lane in visit:
                            obs=[list(map(int,x.split())) for x in run(WORK/lane,str(op),str(n),str(scene),str(loops),str(seed),str(m)).splitlines()]
                            if len(obs)!=4 or min(t[0] for t in obs)<0:raise ValueError(obs)
                            results=[result for _,result in obs]
                            if checksums is None:
                                checksums=results
                            elif results!=checksums:
                                raise ValueError(f'{lane}: different output for {OPS[op]} size {n} case {scene}')
                            rows.append([seed,n,op,scene,loops,m,block,lane,obs])
                            med[lane].append(statistics.median(x[0] for x in obs[1:])/loops)
                    summaries.append(dict(seed=seed,size=n,operation=OPS[op],scene=scene,ns={k:statistics.median(v) for k,v in med.items()}))
    (a.out/'summary.json').write_text(json.dumps(summaries,indent=2)+'\n')
    raw=a.out/'raw.json.gz';raw.write_bytes(gzip.compress(json.dumps(rows,separators=(',',':')).encode(),mtime=0))
    meta=json.loads((WORK/'build.json').read_text());meta.update(cpu=cpu,platform=platform.platform(),elapsed_seconds=time.monotonic()-start,
        raw_sha256=digest(raw),raw_columns=['seed','length','op','scene','calls','needle_length','block','lane','elapsed_ns_checksum'],operations=OPS,
        note='Four visits in each process, first discarded. ns per call includes common external operation dispatch. Hot working set, static musl O2.')
    (a.out/'manifest.json').write_text(json.dumps(meta,indent=2)+'\n')

if __name__=='__main__':
    try: main()
    except subprocess.CalledProcessError as exc:
        print(exc.stdout,exc.stderr);raise
