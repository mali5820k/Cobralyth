#!/usr/bin/env python3
import argparse,json,os,subprocess,hashlib,random,statistics,re
from pathlib import Path
p=argparse.ArgumentParser();p.add_argument('--compiler',type=Path,required=True);p.add_argument('--zig',type=Path,required=True);p.add_argument('--out',type=Path,required=True);a=p.parse_args();r=Path(__file__).resolve().parents[2];out=a.out.resolve();out.mkdir(parents=True,exist_ok=True);cpu=min(os.sched_getaffinity(0));lanes={}
for lane in ['disabled','enabled']:
 env=dict(os.environ,CLYTH_HOME=str(r),CLYTH_DISTRIBUTION_ROOT=str(r),CLYTH_ZIG=str(a.zig.resolve()),CLYTH_CORE_IR='1',CLYTH_PRODUCTION_LTO='off',CLYTH_CORE_CHARACTER_LITERALS='0' if lane=='disabled' else '1',CLYTH_KEEP_TEMP='1')
 exe=out/lane
 with (out/(lane+'.log')).open('w') as f:subprocess.run([a.compiler.resolve(),'build',r/'optimizer/tests/web_token_observer.clyth','--mecc=true','-j4','-o',exe],cwd=r,env=env,stdout=f,stderr=subprocess.STDOUT,check=True)
 lanes[lane]=exe
samples=[];summary=[]
for size in [4,64,256,4096]:
 data=out/f'input-{size}.txt';data.write_bytes(b'a'*size);count=max(3000,10000000//size)
 def run(lane):return json.loads(subprocess.run(['taskset','-c',str(cpu),str(lanes[lane]),str(data),str(count)],capture_output=True,check=True).stdout)
 for lane in lanes:run(lane)
 for rep in range(9):
  order=list(lanes);random.Random(rep+31).shuffle(order)
  for lane in order:
   d=run(lane);assert d['checksum']==count;samples.append({'size':size,'lane':lane,'rep':rep,'count':count,'ns':d['elapsed_ns']/count})
 for lane in lanes:
  v=[x['ns'] for x in samples if x['size']==size and x['lane']==lane];summary.append({'size':size,'lane':lane,'median_ns':statistics.median(v),'min_ns':min(v),'max_ns':max(v)})
 print(summary[-2:],flush=True)
(out/'results.json').write_text(json.dumps({'status':'PASS','oracle':'Existing web_token header/method validator on runtime-created valid tokens. Character literal Core admission toggled; observation-window enabled in both lanes. Method-level oracle, not HTTP throughput.','cpu':cpu,'binary_sha256':{n:hashlib.sha256(x.read_bytes()).hexdigest() for n,x in lanes.items()},'summary':summary,'samples':samples},indent=2))
