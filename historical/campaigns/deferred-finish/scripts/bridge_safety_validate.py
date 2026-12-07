#!/usr/bin/env python3
"""Paired bridge/fallback correctness and structural codegen, no benchmark."""
import argparse, hashlib, json, os, re, subprocess
from pathlib import Path
p=argparse.ArgumentParser();p.add_argument('--compiler',type=Path,required=True);p.add_argument('--zig',type=Path,required=True);p.add_argument('--work',type=Path,required=True);a=p.parse_args();root=Path(__file__).resolve().parents[2];work=a.work.resolve();work.mkdir(parents=True,exist_ok=True)
e=dict(os.environ,CLYTH_HOME=str(root),CLYTH_DISTRIBUTION_ROOT=str(root),CLYTH_ZIG=str(a.zig.resolve()),CLYTH_CORE_IR='1',CLYTH_PRODUCTION_LTO='off',CLYTH_CORE_IR_STATS='1',CLYTH_CORE_DEFERRED_SLOT='Socket.pending',CLYTH_CORE_DEFERRED_LINEAGE='install')
positive=['generation_static_transport_matched','generation_preinstall_exception','generation_null_owner']
negative=['generation_live_borrow_clear','generation_derived_alias_escape','generation_repeat_move_fallback','generation_slot_address_fallback','generation_owner_callback_fallback','generation_independent_alias','generation_queue_reentrant','generation_exception_pending','generation_foreign_owner_fallback','generation_foreign_carrier_fallback']
rows=[]
for case in positive+negative:
 for lane,enabled in [('fallback','0'),('bridge','1')]:
  env=dict(e,CLYTH_CORE_DEFERRED_ELISION=enabled);output=work/(case+'-'+lane);compile_only=case.startswith('generation_foreign_')
  if compile_only:output=output.with_suffix('.ll')
  cmd=[str(a.compiler.resolve()),'build',str(root/'deferred-finish/tests'/(case+'.clyth')),'--mecc=true','-j1','-o',str(output)]
  if compile_only:cmd.append('--emit-llvm-ir')
  q=subprocess.run(cmd,env=env,cwd=root,capture_output=True,text=True,timeout=240);log=q.stdout+q.stderr;(work/(case+'-'+lane+'.log')).write_text(log);assert q.returncode==0,(case,lane,q.returncode,log[-5000:])
  run=None
  if not compile_only:
   q=subprocess.run([str(output)],capture_output=True,text=True,timeout=60);run=q.returncode;assert run==0,(case,lane,run,q.stdout,q.stderr)
  plans=re.findall(r'CLYTH_CORE_DEFERRED_FUNCTION_PLAN[^\n]*',log);global_valid=bool(re.search(r'CLYTH_CORE_DEFERRED_GLOBAL Socket.pending valid=1\b',log))
  if lane=='bridge' and case in positive:assert global_valid and plans,(case,log[-5000:])
  if lane=='bridge' and case in negative:assert not global_valid and not plans,(case,plans)
  row={'case':case,'lane':lane,'build':'PASS','run':run,'compileOnly':compile_only,'globalStatic':global_valid,'plans':plans};rows.append(row);print(case,lane,'PASS',flush=True)
# Same source through the fallback and bridge emission paths. Count the exact
# allocator body, not total imported definitions or whole-program static calls.
volume={}
for lane,enabled in [('fallback','0'),('bridge','1')]:
 env=dict(e,CLYTH_CORE_DEFERRED_ELISION=enabled);ir=work/('matched-'+lane+'.ll')
 q=subprocess.run([str(a.compiler.resolve()),'build',str(root/'deferred-finish/tests/generation_static_transport_matched.clyth'),'--mecc=true','--emit-llvm-ir','-o',str(ir)],env=env,cwd=root,capture_output=True,text=True,timeout=240);assert q.returncode==0,q.stderr[-4000:]
 text=ir.read_text();body=re.search(r'^define [^\n]*@install\([^\n]*\)[^\n]*\{\n(.*?)^}',text,re.M|re.S);assert body,'missing install definition'
 volume[lane]={'installAdoptCalls':len(re.findall(r'call ptr @clyth_estate_adopt\(',body[1])),'llvmBytes':len(text.encode())}
assert volume['bridge']['installAdoptCalls']<volume['fallback']['installAdoptCalls'],volume
result={'status':'PASS','compilerSha256':hashlib.sha256(a.compiler.read_bytes()).hexdigest(),'rows':rows,'codegen':volume,'scope':'Selected bridge and fallback correctness; not H2 performance or complete arbitrary deferred-lifecycle certification.'}
(work/'bridge-safety.json').write_text(json.dumps(result,indent=2));print(json.dumps(volume),flush=True)
