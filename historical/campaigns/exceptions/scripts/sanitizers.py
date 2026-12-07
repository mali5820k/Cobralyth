#!/usr/bin/env python3
"""Host-only packet transport ASan/UBSan; not a production toolchain change."""
import argparse,json,os,subprocess,time
from pathlib import Path
p=argparse.ArgumentParser();p.add_argument('--out',type=Path,required=True);a=p.parse_args();r=Path(__file__).resolve().parents[2];a.out.mkdir(parents=True,exist_ok=True);rows=[]
for name,flags in [('asan-ubsan',['-fsanitize=address,undefined']),('tsan',['-fsanitize=thread'])]:
 exe=a.out/name;c=subprocess.run(['gcc','-std=c11','-D_GNU_SOURCE','-O1','-g','-fno-omit-frame-pointer','-pthread',*flags,r/'exceptions/tests/packet_stress.c','-o',exe],capture_output=True,text=True);row={'name':name,'build_exit':c.returncode};start=time.monotonic()
 if c.returncode==0:
  q=subprocess.run([exe],capture_output=True,text=True,timeout=120,env=dict(os.environ,ASAN_OPTIONS='detect_leaks=0:halt_on_error=1'));row.update(exit=q.returncode,stdout=q.stdout,stderr=q.stderr,status='PASS' if q.returncode==0 else 'FAIL')
  if 'unexpected memory mapping' in q.stderr:row['status']='UNAVAILABLE_HOST_MAPPING'
 else:row.update(status='UNAVAILABLE_BUILD',diagnostic=c.stderr[-2000:])
 row['seconds']=time.monotonic()-start;rows.append(row);print(json.dumps(row),flush=True)
(a.out/'results.json').write_text(json.dumps({'scope':'Diagnostic host GCC packet transport only; generated Clyth/MECC ownership is separately allocation-intercepted. Production remains Zig 0.16.0/musl.','leaksanitizer':'Unavailable: host /proc/task/ptrace restrictions; exact payload destruction counters and generated-code heap interception used separately.','rows':rows},indent=2))
raise SystemExit(1 if any(x['status']=='FAIL' for x in rows) else 0)
