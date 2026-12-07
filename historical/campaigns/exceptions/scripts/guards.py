#!/usr/bin/env python3
import argparse,os,subprocess,json,re,time
from pathlib import Path
p=argparse.ArgumentParser();p.add_argument('--compiler',required=True,type=Path);p.add_argument('--zig',required=True,type=Path);p.add_argument('--out',required=True,type=Path);a=p.parse_args();a.out.mkdir(parents=True,exist_ok=True);r=Path(__file__).resolve().parents[2];env=dict(os.environ,CLYTH_HOME=str(r),CLYTH_DISTRIBUTION_ROOT=str(r),CLYTH_ZIG=str(a.zig.resolve()),CLYTH_CORE_IR='1',CLYTH_PRODUCTION_LTO='off',CLYTH_KEEP_TEMP='1');rows=[]
def build(name,extra=[]):
 dest=a.out/name;q=subprocess.run([str(a.compiler.resolve()),'build',str(r/'exceptions/tests'/(name+'.clyth')),*extra,'-j4','-o',str(dest.resolve())],cwd=r,env=env,capture_output=True,text=True,timeout=180);(a.out/(name+'.log')).write_text(q.stdout+q.stderr);return dest,q
for name,needle in [('reject_raise','raise requires Exception'),('reject_catch','catch requires Exception'),('reject_no_handler','try requires at least one catch')]:
 dest,q=build(name,['--mecc=true']);rows.append(dict(test=name,status='PASS' if q.returncode!=0 and needle in q.stdout+q.stderr else 'FAIL',exit=q.returncode,diagnostic=(q.stdout+q.stderr)[-500:]))
dest,q=build('native_fault',['--mecc=true']);assert q.returncode==0,q.stderr
x=subprocess.run([str(dest.resolve())],capture_output=True,text=True,timeout=5);rows.append(dict(test='arbitrary-invalid-pointer-distinct',status='PASS' if x.returncode not in [0,70,99] and 'NullPointerException' not in x.stderr else 'FAIL',exit=x.returncode))
dest,q=build('basic',['--mecc=false']);assert q.returncode==0,q.stderr
x=subprocess.run([str(dest.resolve())],capture_output=True,timeout=5);rows.append(dict(test='mecc-off-runtime-link',status='PASS' if x.returncode==0 else 'FAIL',exit=x.returncode))
dest,q=build('null',['--mecc=true']);assert q.returncode==0,q.stderr
d=Path(re.findall(r'temporary build directory: (.+)',q.stdout+q.stderr)[-1]);text=(d/'unit-0.ll').read_text()
def body(name):return re.search(r'define[^\n]*@'+name+r'\([^\n]*\).*?\n}',text,re.S).group(0)
safe,read=body('safe'),body('read');assert 'clyth_exception_push' in read and 'clyth_exception_push' not in safe;assert safe.count('icmp eq ptr')==1 and 'icmp ne ptr' not in safe
rows.append(dict(test='guard-codegen',status='PASS',explicit_null_comparisons=1,proven_path_implicit_guards=0,unproven_dereference_raises=True));(a.out/'results.json').write_text(json.dumps(dict(status='PASS' if all(x['status']=='PASS' for x in rows) else 'FAIL',rows=rows),indent=2));print(json.dumps(rows,indent=2));raise SystemExit(0 if all(x['status']=='PASS' for x in rows) else 1)
