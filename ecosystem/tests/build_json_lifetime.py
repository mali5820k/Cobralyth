#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2022 Muhammad H. Ali (mali5820k)
# SPDX-License-Identifier: MIT
import argparse,os,shutil,subprocess,json,hashlib
from pathlib import Path
p=argparse.ArgumentParser();p.add_argument('--compiler',type=Path,required=True);p.add_argument('--zig',type=Path,required=True);p.add_argument('--out',type=Path,required=True);a=p.parse_args();r=Path(__file__).resolve().parents[2];out=a.out.resolve();out.mkdir(parents=True,exist_ok=True)
for n in ['module-src','third-party','scripts']:shutil.copytree(r/n,out/n,dirs_exist_ok=True)
p=out/'module-src/runtime/yyjson_clyth/src/yyjson.clyth';s=p.read_text().replace('struct YYDocument {','''int64 yy_doc_created=0
int64 yy_doc_freed=0
struct YYDocument {
 constructor(){yy_doc_created+=1}
 on_free(){yy_doc_freed+=1}''');p.write_text(s)
src=out/'lifetime.clyth';src.write_text('''import yyjson_clyth
import file-io
void barrier(){}
int32 main(){
 string source="{\\\"message\\\":\\\"kept source\\\",\\\"array\\\":[1,true,null]}"
 for int64 i=0;i<1000;i+=1{
  {JSONModel model=JSON.parse(&source);if !model.valid{return 1};string output="";JSON.stringify_into(model,&output);if output!=source{return 2}}
  barrier();if yy_doc_created!=yy_doc_freed{println(`borrowed ${i}: ${yy_doc_created} ${yy_doc_freed}`);return 3}
 }
 for int64 i=0;i<1000;i+=1{
  {JSONModel model=JSON.parse(source);if !model.valid{return 4}}
  barrier();if yy_doc_created!=yy_doc_freed{println(`value ${i}: ${yy_doc_created} ${yy_doc_freed}`);return 5}
 }
 println(`${yy_doc_created} ${yy_doc_freed}`);return 0
}
''')
env=dict(os.environ,CLYTH_HOME=str(out),CLYTH_DISTRIBUTION_ROOT=str(out),CLYTH_ZIG=str(a.zig.resolve()),CLYTH_CORE_IR='1',CLYTH_PRODUCTION_LTO='off')
with (out/'build.log').open('w') as log:build=subprocess.run([a.compiler.resolve(),'build',src,'--mecc=true','-j4','-o',out/'test'],env=env,stdout=log,stderr=subprocess.STDOUT)
result={'status':'FAIL','build_exit':build.returncode}
if build.returncode==0:
 run=subprocess.run([out/'test'],capture_output=True,timeout=30);result.update(status='PASS' if run.returncode==0 else 'FAIL',exit_code=run.returncode,stdout=run.stdout.decode(),stderr=run.stderr.decode(),binary_sha256=hashlib.sha256((out/'test').read_bytes()).hexdigest())
(out/'results.json').write_text(json.dumps(result,indent=2));print(json.dumps(result,indent=2));raise SystemExit(result['status']!='PASS')
