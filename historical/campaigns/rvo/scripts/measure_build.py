#!/usr/bin/env python3
"""Interleaved frozen-source clean builds, compiler work and emitted IR volume."""
import argparse,collections,hashlib,json,os,re,resource,statistics,subprocess,time
from pathlib import Path
p=argparse.ArgumentParser();p.add_argument('--baseline',type=Path,required=True);p.add_argument('--candidate',type=Path,required=True);p.add_argument('--zig',type=Path,required=True);p.add_argument('--out',type=Path,required=True);p.add_argument('--reps',type=int,default=3);p.add_argument('--baseline-source',type=Path);p.add_argument('--previous-candidate',type=Path);a=p.parse_args();r=Path(__file__).resolve().parents[2];b=a.out.resolve();b.mkdir(parents=True,exist_ok=True)
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
inputs={str(f.relative_to(r)):sha(f) for f in (r/'compiler').rglob('*.clyth')};lanes={'baseline':a.baseline.resolve(),'candidate':a.candidate.resolve()};roots={n:r for n in lanes}
if a.baseline_source:lanes={'baseline-checkpoint':a.baseline.resolve(),'baseline-common-source':a.baseline.resolve(),'candidate':a.candidate.resolve()};roots={n:(a.baseline_source.resolve() if n=='baseline-checkpoint' else r) for n in lanes}
if a.previous_candidate:lanes={'baseline':a.baseline.resolve(),'previous-candidate':a.previous_candidate.resolve(),'candidate':a.candidate.resolve()};roots={n:r for n in lanes}
source_hashes={n:hashlib.sha256(json.dumps({str(f.relative_to(root)):sha(f) for f in sorted((root/'compiler').rglob('*.clyth'))},sort_keys=True).encode()).hexdigest() for n,root in roots.items()};frozen={n:sha(p) for n,p in lanes.items()};rows=[]
runner=b/'resource-run';subprocess.run([r/'scripts/zig-c.sh',r/'ecosystem/tests/resource_run.c','-o',runner],env=dict(os.environ,CLYTH_ZIG=str(a.zig.resolve()),CLYTH_PRODUCTION_LTO='off'),check=True)
for rep in range(a.reps):
 order=list(lanes);order=order[rep%len(order):]+order[:rep%len(order)]
 for lane in order:
  d=b/(lane+'-'+str(rep));d.mkdir();root=roots[lane];env=dict(os.environ,CLYTH_HOME=str(root),CLYTH_DISTRIBUTION_ROOT=str(root),CLYTH_ZIG=str(a.zig.resolve()),CLYTH_CORE_IR='1',CLYTH_PRODUCTION_LTO='off',CLYTH_KEEP_TEMP='1',CLYTH_CORE_RETURN_STORAGE='0' if lane.startswith('baseline') else '1')
  t=time.monotonic();before=resource.getrusage(resource.RUSAGE_CHILDREN)
  # wait4 reports per-run RSS; Python getrusage's ru_maxrss is cumulative.
  with (d/'build.log').open('w') as log:subprocess.run([str(runner),str(lanes[lane]),'build',str(root/'compiler/clyth/bootstrap-v1/cmd/clyth/main.clyth'),'--mecc=true','-j4','-o',str(d/'compiler')],env=env,cwd=root,stdout=log,stderr=subprocess.STDOUT,check=True,timeout=600)
  elapsed=time.monotonic()-t;after=resource.getrusage(resource.RUSAGE_CHILDREN);temp=Path(re.findall(r'temporary build directory: (.+)',(d/'build.log').read_text())[-1]);units=[f for f in temp.glob('*.ll') if not f.name.endswith('.native.ll')];text='\n'.join(f.read_text() for f in units);metrics=(d/'build.log').read_text().split('__RESOURCE__ ')[-1].split()
  row={'rep':rep,'lane':lane,'seconds':elapsed,'user_seconds':after.ru_utime-before.ru_utime,'system_seconds':after.ru_stime-before.ru_stime,'peak_rss_kib':int(metrics[2]),'llvm_units':len(units),'llvm_bytes':sum(f.stat().st_size for f in units),'llvm_instructions':len(re.findall(r'^  (?!;|\}|$)\S',text,re.M)),'llvm_functions':len(re.findall(r'^define ',text,re.M)),'binary_sha256':sha(d/'compiler')};rows.append(row);print(json.dumps(row),flush=True)
  assert all(sha(r/n)==h for n,h in inputs.items());assert all(sha(p)==frozen[n] for n,p in lanes.items())
  for source_lane,source_root in roots.items():assert hashlib.sha256(json.dumps({str(f.relative_to(source_root)):sha(f) for f in sorted((source_root/'compiler').rglob('*.clyth'))},sort_keys=True).encode()).hexdigest()==source_hashes[source_lane]
  (b/'results.json').write_text(json.dumps({'status':'RUNNING','rows':rows},indent=2))
summary={n:{k:statistics.median(x[k] for x in rows if x['lane']==n) for k in ['seconds','user_seconds','system_seconds','peak_rss_kib','llvm_bytes','llvm_instructions','llvm_functions']} for n in lanes}
(b/'results.json').write_text(json.dumps({'status':'PASS','compiler_sha256':frozen,'source_sha256':source_hashes,'method':'3 interleaved clean -j4 builds per lane. baseline-checkpoint uses original source; all other lanes use identical final source. previous-candidate keeps both new rules enabled and isolates the compiler helper implementation change. Both source trees and all compilers stay frozen. No profiling output in timed builds. OS/toolchain caches warm, no Clyth incremental cache. RSS is largest process, not simultaneous process-tree sum.','summary':summary,'rows':rows},indent=2));print(json.dumps(summary),flush=True)
