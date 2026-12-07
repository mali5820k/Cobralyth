#!/usr/bin/env python3
"""Interleaved clean self-builds; frozen compiler/source and fixed CPU affinity."""
import argparse,hashlib,json,os,statistics,subprocess,time
from pathlib import Path
p=argparse.ArgumentParser()
for n in ['baseline','baseline-source','candidate','candidate-source','zig','out']:p.add_argument('--'+n,type=Path,required=True)
p.add_argument('--reps',type=int,default=3);a=p.parse_args();a.out.mkdir(parents=True,exist_ok=True)
cpus=sorted(os.sched_getaffinity(0))[:8];affinity=','.join(map(str,cpus))
lanes={'baseline':(a.baseline,a.baseline_source),'candidate':(a.candidate,a.candidate_source)}
hashes={n:hashlib.sha256(c.read_bytes()).hexdigest() for n,(c,s) in lanes.items()};rows=[];started=time.time()
script=Path(__file__).with_name('build_sample.py')
for rep in range(a.reps):
 for lane in (['baseline','candidate'] if rep%2==0 else ['candidate','baseline']):
  c,s=lanes[lane];d=a.out/(lane+'-'+str(rep))
  with (a.out/(d.name+'.log')).open('w') as log:
   subprocess.run(['taskset','-c',affinity,'python3',script,'--compiler',c.resolve(),'--source',s.resolve(),'--zig',a.zig.resolve(),'--out',d],stdout=log,stderr=subprocess.STDOUT,check=True)
  result=json.loads((d/'result.json').read_text());result.update(lane=lane,rep=rep);rows.append(result)
  for name,(compiler,source) in lanes.items():assert hashlib.sha256(compiler.read_bytes()).hexdigest()==hashes[name]
  summary={name:{'median_seconds':statistics.median(x['wall_seconds'] for x in rows if x['lane']==name),'samples':[x['wall_seconds'] for x in rows if x['lane']==name]} for name in lanes if any(x['lane']==name for x in rows)}
  (a.out/'results.json').write_text(json.dumps({'status':'RUNNING','cpus':cpus,'compiler_sha256':hashes,'summary':summary,'samples':rows},indent=2));print(lane,rep,round(result['wall_seconds'],3),flush=True)
for lane in lanes:
 samples=[x for x in rows if x['lane']==lane]
 assert len({x['source_sha256'] for x in samples})==1
 assert len({x['stripped_sha256'] for x in samples})==1
 assert all(x['unit_ir_hashes']==samples[0]['unit_ir_hashes'] for x in samples)
data=json.loads((a.out/'results.json').read_text());data.update(status='PASS',elapsed_seconds=time.time()-started,method='Fresh build directories, warm pinned Zig dependency cache, no incremental output reuse. Eight fixed logical CPUs, four backend workers. No pipeline profiler. Frozen inputs and exact per-lane output convergence checked.')
(a.out/'results.json').write_text(json.dumps(data,indent=2))
