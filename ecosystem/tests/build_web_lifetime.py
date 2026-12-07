#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2022 Muhammad H. Ali (mali5820k)
# SPDX-License-Identifier: MIT
"""Test-only Request constructor/destructor instrumentation, no shipping counters."""
import argparse,json,os,shutil,subprocess
from pathlib import Path
p=argparse.ArgumentParser();p.add_argument('--compiler',type=Path,required=True);p.add_argument('--zig',type=Path,required=True);p.add_argument('--out',type=Path,required=True);p.add_argument('--before',action='store_true');p.add_argument('--estate-stats',action='store_true');p.add_argument('--heap-stats',action='store_true');a=p.parse_args();r=Path(__file__).resolve().parents[2];out=a.out.resolve();out.mkdir(parents=True,exist_ok=True)
for n in ['module-src','third-party','scripts']:shutil.copytree(r/n,out/n,dirs_exist_ok=True)
m=out/'module-src/runtime/web'
if a.before:
 shutil.copy2(r/'ecosystem/controls/web-per-connection.clyth',m/'src/web.clyth');shutil.copy2(r/'ecosystem/controls/socket-before.c',m/'c-binding/src/socket_binding.c')
f=m/'src/web.clyth';s=f.read_text().replace('struct Request {','''extern C void clyth_test_request_create()
extern C void clyth_test_request_destroy()
extern C int64 clyth_test_created()
extern C int64 clyth_test_destroyed()
struct Request {
 constructor(){clyth_test_request_create()}
 on_free(){clyth_test_request_destroy()}''');f.write_text(s)
f=m/'c-binding/src/socket_binding.c';f.write_text(f.read_text()+'''
#include <stdatomic.h>
static atomic_llong request_created,request_destroyed;
void clyth_test_request_create(void){atomic_fetch_add(&request_created,1);}
void clyth_test_request_destroy(void){atomic_fetch_add(&request_destroyed,1);}
int64_t clyth_test_created(void){return atomic_load(&request_created);}
int64_t clyth_test_destroyed(void){return atomic_load(&request_destroyed);}
''')
f=out/'server.clyth';s=(r/'examples/web/server.clyth').read_text().replace(' return app.listen(port)',' app.get("/metrics",(Request* request)=>{int64 created=clyth_test_created();int64 destroyed=clyth_test_destroyed();return Response.text(`${created},${destroyed}`)})\n return app.listen(port)');f.write_text(s)
if a.estate_stats:
 f=out/'server.clyth';s=f.read_text();s='extern C int64 clyth_test_estate_stat(int32 kind)\n'+s;s=s.replace('return Response.text(`${created},${destroyed}`)','int64 estates=clyth_test_estate_stat(0);int64 members=clyth_test_estate_stat(1);int64 slots=clyth_test_estate_stat(2);return Response.text(`${created},${destroyed},${estates},${members},${slots}`)');f.write_text(s)
env=dict(os.environ,CLYTH_HOME=str(out),CLYTH_DISTRIBUTION_ROOT=str(out),CLYTH_ZIG=str(a.zig.resolve()),CLYTH_CORE_IR='1',CLYTH_PRODUCTION_LTO='off',CLYTH_CORE_NATIVE_OBSERVERS='0')
if a.heap_stats:
 import shlex
 f=m/'c-binding/src/socket_binding.c';f.write_text(f.read_text()+'\n'+(r/'ecosystem/tests/heap_counters.c').read_text())
 f=out/'server.clyth';s=f.read_text();s='extern C int64 clyth_test_heap_stat(int32 kind)\n'+s;s=s.replace('return Response.text(`${created},${destroyed},${estates},${members},${slots}`)','int64 allocations=clyth_test_heap_stat(0);int64 bytes=clyth_test_heap_stat(1);return Response.text(`${created},${destroyed},${estates},${members},${slots},${allocations},${bytes}`)');s=s.replace('return Response.text(`${created},${destroyed}`)','int64 allocations=clyth_test_heap_stat(0);int64 bytes=clyth_test_heap_stat(1);return Response.text(`${created},${destroyed},-1,-1,-1,${allocations},${bytes}`)');f.write_text(s)
 wrapper=out/'heap-cc.py';wrapper.write_text('#!/usr/bin/env python3\nimport os,sys,re\nfrom pathlib import Path\na=sys.argv[1:]\nfor v in a:\n if v.endswith(".ll") and Path(v).is_file():\n  p=Path(v);s=p.read_text()\n  for name in ["malloc","calloc","realloc","free"]:s=re.sub("@"+name+r"\\b","@clyth_test_"+name,s)\n  p.write_text(s)\nif any(v.endswith(".c") for v in a):a += ["-D"+n+"=clyth_test_"+n for n in ["malloc","calloc","realloc","free"]]\nos.execv('+repr(str(r/'scripts/zig-c.sh'))+', ['+repr(str(r/'scripts/zig-c.sh'))+']+a)\n');wrapper.chmod(0o755);env['CLYTH_ZIG_CC']=str(wrapper)

with (out/'build.log').open('w') as log:subprocess.run([a.compiler.resolve(),'build',f,'--mecc=true','-j4','-o',out/'server'],env=env,stdout=log,stderr=subprocess.STDOUT,check=True)
print(out/'server')
