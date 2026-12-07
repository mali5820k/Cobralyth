#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2022 Muhammad H. Ali (mali5820k)
# SPDX-License-Identifier: MIT
import argparse,hashlib,json,os,subprocess,time
from pathlib import Path
p=argparse.ArgumentParser();p.add_argument('--compiler',type=Path,required=True);p.add_argument('--zig',type=Path,required=True);p.add_argument('--out',type=Path,required=True);a=p.parse_args();r=Path(__file__).resolve().parents[2];b=a.out.resolve();b.mkdir(parents=True,exist_ok=True)
env=dict(os.environ,CLYTH_HOME=str(r),CLYTH_DISTRIBUTION_ROOT=str(r),CLYTH_ZIG=str(a.zig.resolve()),CLYTH_CORE_IR='1',CLYTH_PRODUCTION_LTO='off');rows=[]
def build(name,src,home=r,run=True):
 e=dict(env,CLYTH_HOME=str(home),CLYTH_DISTRIBUTION_ROOT=str(home));start=time.monotonic()
 if home!=r:e['CLYTH_CORE_NATIVE_OBSERVERS']='0'
 with (b/(name+'.log')).open('w') as log:subprocess.run([a.compiler.resolve(),'build',src,'--mecc=true','-j4','-o',b/name],env=e,stdout=log,stderr=subprocess.STDOUT,check=True,timeout=180)
 row={'name':name,'build_seconds':time.monotonic()-start,'sha256':hashlib.sha256((b/name).read_bytes()).hexdigest(),'bytes':(b/name).stat().st_size}
 if run:
  x=subprocess.run([b/name],capture_output=True,timeout=60);row.update(exit_code=x.returncode,stdout=x.stdout.decode(),stderr=x.stderr.decode());assert x.returncode==0,row
 rows.append(row);(b/'checks.json').write_text(json.dumps(rows,indent=2));print(name,'PASS',flush=True)
for name,src in [('json-surface','ecosystem/tests/json_surface.clyth'),('json-concurrency','ecosystem/tests/json_concurrency.clyth'),('json-native','release/tests/json_native.clyth'),('json-index','release/tests/json_index.clyth'),('ui-retained','ecosystem/tests/ui_retained.clyth')]:build(name,r/src)
overlay=b/'raylib-control';subprocess.run(['python3',r/'ecosystem/tests/build_raylib_control.py','--out',overlay],check=True)
for name in ['raylib_differential','raylib_input']:build(name,r/'ecosystem/tests'/(name+'.clyth'),overlay)
build('raylib-native',r/'ecosystem/tests/raylib_bench.clyth',overlay,False)
cc=r/'scripts/zig-c.sh';ref=overlay/'module-src/runtime/raylib_reference/c-binding/src'
subprocess.run([cc,'-O2','-I',ref,'-c',ref/'reference.c','-o',b/'raylib-reference.o'],env=env,check=True)
subprocess.run([cc,'-O2',r/'ecosystem/tests/raylib_bench.c',b/'raylib-reference.o','-lm','-o',b/'raylib-c'],env=env,check=True)
subprocess.run([cc,'-O2','-pthread',r/'ecosystem/tests/http_load.c','-o',b/'http-load'],env=env,check=True)
build('web-server',r/'examples/web/server.clyth',r,False)
subprocess.run(['python3',r/'release/tests/web.py',b/'web-server','--out',b/'web-protocol.json'],check=True,timeout=90)
print('FINAL FOCUSED CHECKS PASS',flush=True)
