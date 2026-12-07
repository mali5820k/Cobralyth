#!/usr/bin/env python3
"""Focused exception runtime checks, with concise durable results."""
import argparse,json,os,pathlib,subprocess,time
p=argparse.ArgumentParser();p.add_argument('--compiler',type=pathlib.Path,required=True);p.add_argument('--zig',type=pathlib.Path,required=True);p.add_argument('--out',type=pathlib.Path,required=True);p.add_argument('--tests',nargs='*');a=p.parse_args();r=pathlib.Path(__file__).resolve().parents[2];a.out.mkdir(parents=True,exist_ok=True)
env=dict(os.environ,CLYTH_HOME=str(r),CLYTH_DISTRIBUTION_ROOT=str(r),CLYTH_ZIG=str(a.zig.resolve()),CLYTH_CORE_IR='1',CLYTH_PRODUCTION_LTO='off',CLYTH_KEEP_TEMP='1')
cases=a.tests or ['arguments', 'array_construction', 'array_resize', 'basic', 'catch_pointer_escape', 'catch_values', 'cleanup_nested', 'destructor_raise', 'exception_destructor', 'expression_cleanup', 'ffi_barrier', 'index_protocol_failure', 'legacy', 'legacy_callable', 'managed_cleanup', 'more_expression_cleanup', 'nested_partial', 'null', 'null_surfaces', 'parent_failure', 'partial', 'pool_failure', 'protocol_failure', 'return_cleanup', 'return_pointer_cleanup', 'temporary_destructor', 'thread_promise', 'uncaught']
rows=[]
for name in cases:
 target=a.out/name;start=time.monotonic()
 b=subprocess.run([str(a.compiler.resolve()),'build',str(r/'exceptions/tests'/(name+'.clyth')),'--mecc=true','-j4','-o',str(target.resolve())],env=env,cwd=r,capture_output=True,text=True,timeout=180)
 (a.out/(name+'.build.log')).write_text(b.stdout+b.stderr)
 row=dict(test=name,build_exit=b.returncode)
 if b.returncode==0:
  try:
   q=subprocess.run([str(target.resolve())],capture_output=True,text=True,timeout=40);expected=70 if name in ['uncaught','ffi_barrier'] else 0
   row.update(exit=q.returncode,stdout=q.stdout,stderr=q.stderr,status='PASS' if q.returncode==expected else 'FAIL')
   if name=='uncaught' and not all(x in q.stderr for x in ['IOException','uncaught test','leaf()','middle()','main()']):row['status']='FAIL'
   if name=='uncaught' and q.stdout!='CLEANUP\n':row['status']='FAIL'
   if name=='ffi_barrier' and 'untranslated extern C callback boundary' not in q.stderr:row['status']='FAIL'
  except subprocess.TimeoutExpired:row.update(status='FAIL',exit=124)
 else:row.update(status='FAIL',diagnostic=(b.stdout+b.stderr)[-2500:])
 row['seconds']=time.monotonic()-start;rows.append(row);print(json.dumps(row),flush=True)
 (r/'exceptions/results/focused.json').write_text(json.dumps(rows,indent=2))
raise SystemExit(0 if all(x['status']=='PASS' for x in rows) else 1)
