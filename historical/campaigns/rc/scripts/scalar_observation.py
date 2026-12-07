#!/usr/bin/env python3
"""Runtime and mechanical regression for the Core held-slot scalar read proof."""
import argparse,json,os,re,subprocess,time
from pathlib import Path
p=argparse.ArgumentParser();p.add_argument('--compiler',type=Path,required=True);p.add_argument('--baseline',type=Path,help='Optional previous compiler; otherwise use the candidate with Core disabled');p.add_argument('--zig',type=Path,required=True);p.add_argument('--out',type=Path,required=True);a=p.parse_args();r=Path(__file__).resolve().parents[2];a.out.mkdir(parents=True,exist_ok=True);rows=[]
env=dict(os.environ,CLYTH_HOME=str(r),CLYTH_DISTRIBUTION_ROOT=str(r),CLYTH_ZIG=str(a.zig.resolve()),CLYTH_CORE_IR='1',CLYTH_PRODUCTION_LTO='off',CLYTH_KEEP_TEMP='1')
for lane,compiler in [('baseline',a.baseline or a.compiler),('candidate',a.compiler),('demand-disabled',a.compiler)]:
 exe=a.out/lane
 lane_env=env|({'CLYTH_CORE_IR':'0'} if lane=='baseline' and a.baseline is None else {})|({'CLYTH_CORE_CUSTODY_DEMAND':'0'} if lane=='demand-disabled' else {})
 with (a.out/(lane+'.log')).open('w') as log:subprocess.run([compiler.resolve(),'build',r/'rc/tests/scalar_observation.clyth','--mecc=true','-j4','-o',exe],env=lane_env,stdout=log,stderr=subprocess.STDOUT,check=True)
 q=subprocess.run([exe],capture_output=True,text=True,timeout=30);assert q.returncode==0,(lane,q.returncode,q.stderr)
 directory=Path(re.findall(r'temporary build directory: (.+)',(a.out/(lane+'.log')).read_text())[-1]);text='\n'.join(f.read_text() for f in directory.glob('*.ll') if not f.name.endswith('.native.ll'));functions={}
 for name in ['copyBytes','copyWithEffect','readPointer']:
  m=re.search(r'^define [^\n]*@'+name+r'\([^\n]*\{\n.*?^}',text,re.M|re.S);assert m,name;body=m[0];functions[name]={'custody_queries':body.count('call ptr @clyth_estate_target'),'null_guards':body.count('null indexed pointer'),'null_fail_blocks':len(re.findall(r'^nullref.fail',body,re.M)),'root_stores':body.count('call void @clyth_estate_store'),'index_effect_calls':len(re.findall(r'call [^\n]*@effectIndex\(',body))}
 rows.append({'lane':lane,'status':'PASS','functions':functions})
assert rows[0]['functions']['copyBytes']['custody_queries']>0
assert rows[1]['functions']['copyBytes']['custody_queries']==0
assert rows[1]['functions']['copyBytes']['null_fail_blocks']>0
assert rows[2]['functions']['copyWithEffect']['custody_queries']>0
for row in rows[1:]:
 effect=row['functions']['copyWithEffect']
 assert effect['root_stores']>0 and effect['null_fail_blocks']>0 and effect['index_effect_calls']==1
 assert row['functions']['readPointer']['custody_queries']>0
assert rows[1]['functions']['readPointer']['custody_queries']>0
(a.out/'results.json').write_text(json.dumps({'status':'PASS','rows':rows,'baseline_mode':'previous compiler' if a.baseline else 'same compiler with Core OFF (diagnostic only)','proof':'Original held-slot scalar proof still rejects effectful indexes when demand elimination is disabled. The new origin-tagged demand pass may omit an unused query without moving an effect. Root stores, null guards, index-effect invocation, and demanded managed pointer-return custody remain.'},indent=2));print('PASS')
