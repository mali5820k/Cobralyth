#!/usr/bin/env python3
import argparse,os,subprocess,json,hashlib
from pathlib import Path
p=argparse.ArgumentParser();p.add_argument('--compiler',type=Path,required=True);p.add_argument('--zig',type=Path,required=True);p.add_argument('--work',type=Path,required=True);a=p.parse_args();root=Path(__file__).resolve().parents[2];work=a.work.resolve();work.mkdir(parents=True,exist_ok=True)
e=dict(os.environ,CLYTH_STATIC_OWNERSHIP_DEBUG='1',CLYTH_HOME=str(root),CLYTH_DISTRIBUTION_ROOT=str(root),CLYTH_ZIG=str(a.zig.resolve()),CLYTH_CORE_IR='1',CLYTH_PRODUCTION_LTO='off',CLYTH_EXPERIMENT_STATIC_TYPES='Item,Box',CLYTH_EXPERIMENT_STATIC_OWNERS='Box.child,Box.backing,Owner.pending,Owner.child')
rows=[]
for case in ['argument_exception','argument_transfer','container_return_borrow','ownership_transport','auto_continuation','call_continuation','deferred_continuation','exception_cleanup','destructor_exception','exception_pending','return_cleanup_exception','growth_copy','container_field_move','borrowed_return','shared_fallback','backing_owner','stack_value_borrow','borrow_publication','constructor_publication','shared_retirement']:
 exe=work/case;q=subprocess.run([str(a.compiler.resolve()),'build',str(root/'static-experiment/tests'/(case+'.clyth')),'--mecc=true','-j4','-o',str(exe)],env=(dict(e,CLYTH_EXPERIMENT_STATIC_SHARED_TYPES='Item') if case=='shared_retirement' else e),capture_output=True,text=True,timeout=300);log=q.stdout+q.stderr;(work/(case+'-build.log')).write_text(log)
 row={'case':case,'buildReturnCode':q.returncode};rows.append(row)
 if q.returncode!=0:row.update(status='FAIL',diagnostic=log[-4000:])
 else:
  q=subprocess.run([str(exe)],capture_output=True,text=True,timeout=60);(work/(case+'-run.log')).write_text(q.stdout+q.stderr);row.update(runReturnCode=q.returncode,diagnostic=q.stdout+q.stderr)
  if case=='borrow_publication':row['status']='PASS' if q.returncode==-6 and 'ownership publication' in q.stderr else 'FAIL'
  else:row['status']='PASS' if q.returncode==0 else 'FAIL'
 print(case,row['status'],row.get('runReturnCode'),row.get('diagnostic','')[-400:],flush=True)
result={'status':'PASS' if all(r['status']=='PASS' for r in rows) else 'FAIL','compilerSha256':hashlib.sha256(a.compiler.read_bytes()).hexdigest(),'rows':rows,'selector':e['CLYTH_EXPERIMENT_STATIC_TYPES'],'owners':e['CLYTH_EXPERIMENT_STATIC_OWNERS']};(work/'focused.json').write_text(json.dumps(result,indent=2));raise SystemExit(0 if result['status']=='PASS' else 1)
