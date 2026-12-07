#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2022 Muhammad H. Ali (mali5820k)
# SPDX-License-Identifier: MIT
import argparse,json,os,shutil,subprocess
from pathlib import Path
p=argparse.ArgumentParser();p.add_argument('--compiler',type=Path,required=True);p.add_argument('--zig',type=Path,required=True);p.add_argument('--out',type=Path,required=True);p.add_argument('--numeric',action='store_true',help='Default numeric conversion instead of raw-number profile');a=p.parse_args();r=Path(__file__).resolve().parents[2];out=a.out.resolve();out.mkdir(parents=True,exist_ok=True)
overlay=out/'overlay';overlay.mkdir(exist_ok=True)
for name in ['module-src','third-party','scripts']:shutil.copytree(r/name,overlay/name,dirs_exist_ok=True)
module=overlay/'module-src/runtime/yyjson';(module/'src').mkdir(parents=True,exist_ok=True);(module/'c-binding/src').mkdir(parents=True,exist_ok=True)
shutil.copy2(r/'optional/yyjson/yyjson.clyth',module/'src/yyjson.clyth')
s=(r/'optional/yyjson/binding.c').read_text()
if not a.numeric:s=s.replace('yyjson_read(text,(size_t)length,0)','yyjson_read(text,(size_t)length,YYJSON_READ_NUMBER_AS_RAW)')
(module/'c-binding/src/binding.c').write_text(s)
up=r/'ecosystem/upstream/yyjson'
for name in ['yyjson.c','yyjson.h']:shutil.copy2(up/'src'/name,module/'c-binding/src'/name)
(module/'project.json').write_text('{"ProjectName":"yyjson","ProjectType":"Module","Version":"0.12.0","Entry":"src/yyjson.clyth"}')
(module/'package.json').write_text('{"Dependencies":[]}')
(module/'c-binding/fetch-vendors.sh').write_text('#!/bin/sh\nset -e\ncd "$(dirname "$0")/src"\npwd\n');(module/'c-binding/fetch-vendors.sh').chmod(0o755)
env=dict(os.environ,CLYTH_HOME=str(overlay),CLYTH_DISTRIBUTION_ROOT=str(overlay),CLYTH_ZIG=str(a.zig.resolve()),CLYTH_CORE_IR='1',CLYTH_PRODUCTION_LTO='off',CLYTH_CORE_NATIVE_OBSERVERS='0')
cc=r/'scripts/zig-c.sh';inc=str(module/'c-binding/src')
subprocess.run([cc,'-O2',r/'ecosystem/tests/resource_run.c','-o',out/'resource-run'],env=env,check=True)
for name in ['binding','yyjson']:subprocess.run([cc,'-O2','-I',inc,'-c',module/'c-binding/src'/(name+'.c'),'-o',out/(name+'.o')],env=env,check=True)
subprocess.run([cc,'-O2',r/'benchmarks/c/json/yyjson_kernel.c',out/'binding.o',out/'yyjson.o','-o',out/'yyjson-c'],env=env,check=True)
native=out/'yyjson_value_bench.clyth';text=(r/'ecosystem/tests/yyjson_bench.clyth').read_text();native.write_text(text.replace(',32)',',0)') if a.numeric else text)
borrowed=out/'yyjson_borrow_bench.clyth';borrowed.write_text(native.read_text().replace('JSON.parse(input,','JSON.parse(&input,').replace('text=yy_write(d);sum+=text.length','yy_write_into(d,&text);sum+=text.length'))
for name,src in [('yyjson-native-borrowed',borrowed),('yyjson-ffi',r/'benchmarks/clyth/json/yyjson_kernel.clyth'),('yyjson-native',native)]:
 lane_env=dict(env)
 if name!='yyjson-ffi':lane_env.pop('CLYTH_CORE_NATIVE_OBSERVERS',None)
 with (out/(name+'.log')).open('w') as log:subprocess.run([a.compiler.resolve(),'build',src,'--mecc=true','-j4','-o',out/name],env=lane_env,stdout=log,stderr=subprocess.STDOUT,check=True)
(out/'controls.json').write_text(json.dumps({'revision':'8b4a38dc994a110abaec8a400615567bd996105f','parse_flags':'default numeric (0)' if a.numeric else 'YYJSON_READ_NUMBER_AS_RAW','production':'Core ON O2 LTO OFF MECC ON','foreign_observer':'native production default; FFI control uses conservative fallback (disabled)' ,'native_role':'default numeric profile' if a.numeric else 'strict/raw-number profile'},indent=2))
print('CONTROLS BUILT',flush=True)
