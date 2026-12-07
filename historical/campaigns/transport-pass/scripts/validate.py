from pathlib import Path
import os,subprocess,re,json,argparse
p=argparse.ArgumentParser();p.add_argument('--compiler',type=Path,required=True);p.add_argument('--baseline',type=Path);p.add_argument('--zig',type=Path,required=True);p.add_argument('--work',type=Path,required=True);a=p.parse_args();r=Path(__file__).resolve().parents[2];w=a.work.resolve();w.mkdir(exist_ok=True);e=dict(os.environ,CLYTH_HOME=str(r),CLYTH_DISTRIBUTION_ROOT=str(r),CLYTH_ZIG=str(a.zig.resolve()),CLYTH_CORE_IR='1',CLYTH_CORE_IR_STATS='1',CLYTH_CORE_DEFERRED_STATS='1',CLYTH_PRODUCTION_LTO='off',CLYTH_STATIC_OWNERSHIP_DEBUG='0');rows=[]
lanes=([('before',str(a.baseline.resolve()))] if a.baseline else [])+[('after',str(a.compiler.resolve()))]
for lane,c in lanes:
 for case in sorted((r/'transport-pass/tests').glob('*.clyth')):
  output=w/(case.stem+'-'+lane);ir=output.with_suffix('.ll');compile_only=case.stem in ('unknown_alias','exception_fault')
  q=subprocess.run([c,'build',str(case),'--mecc=true','--emit-llvm-ir','-o',str(ir)],env=e,capture_output=True,text=True,timeout=120);log=q.stdout+q.stderr;(w/(output.name+'-ir.log')).write_text(log);assert q.returncode==0,(case,lane,log[-4000:]);s=ir.read_text();functions={}
  for m in re.finditer(r'^define [^\n]*@([^ (]+)[^\n]*\{\n(.*?)^}',s,re.M|re.S):
   if m[1] in ('main','work'):functions[m[1]]={k:len(re.findall(r'call [^\n]*@clyth_estate_'+k+r'\(',m[2])) for k in ('target','store','create','release','adopt')}
  assert '@clyth_static_' not in s,(case,lane,'unexpected checked runtime')
  if not compile_only:
   q=subprocess.run([c,'build',str(case),'--mecc=true','-j4','-o',str(output)],env=e,capture_output=True,text=True,timeout=120);assert q.returncode==0,(case,lane,q.stdout,q.stderr[-4000:]);q=subprocess.run([str(output)],capture_output=True,text=True,timeout=20);assert q.returncode==0,(case,lane,q.returncode,q.stdout,q.stderr)
  if lane=='after' and case.stem in ('closed_borrows','closed_clear','closed_generation','generation_multiple_borrows'):
   assert all(all(v==0 for v in calls.values()) for calls in functions.values()),(case,functions)
  if lane=='after' and case.stem=='selective_fallback':assert functions['work']['adopt']==1 and functions['work']['create']==1,functions
  row=dict(case=case.stem,lane=lane,functions=functions,status='PASS',staticProjection='CLYTH_CORE_STATIC_TRANSFER' in log,captures=re.findall(r'CLYTH_CORE_DEFERRED_CAPTURES[^\n]+',log));rows.append(row);print(case.stem,lane,functions,flush=True)
(r/'transport-pass/results/oracles.json').write_text(json.dumps({'status':'PASS','rows':rows},indent=2))
