#!/usr/bin/env python3
"""Instrument initial legacy parameter roots in a kept build, then relink audit."""
import argparse,re,subprocess
from pathlib import Path
p=argparse.ArgumentParser();p.add_argument('--build',type=Path,required=True);p.add_argument('--zig',required=True);a=p.parse_args();b=a.build;cc=[a.zig,'cc','-target','x86_64-linux-musl','-O2']
for src in b.glob('unit-*.ll'):
 if not re.fullmatch(r'unit-[0-9]+',src.stem):continue
 s=src.read_text();count=[0]
 def body(m):
  text=m[0];slots=set(re.findall(r'store ptr %arg\.[\w.]+, ptr (%[\w.]+)',text));channels=set(re.findall(r'(%[\w.]+) = getelementptr ptr, ptr %custody, i64 \d+',text));targets={v for v,ch in re.findall(r'(%[\w.]+) = load ptr, ptr (%[\w.]+)',text) if ch in channels}
  def store(n):
   if n[1] in slots and n[2] in targets:count[0]+=1;return n[0].replace('@clyth_estate_store','@clyth_test_parameter_store')
   return n[0]
  text=re.sub(r'call void @clyth_estate_store\(ptr null, ptr (%[\w.]+), ptr (%[\w.]+)\)',store,text)
  def hybrid(n):
   if n[1] in slots:count[0]+=1;return n[0].replace('@clyth_static_hybrid_local','@clyth_test_static_parameter')
   return n[0]
  return re.sub(r'call void @clyth_static_hybrid_local\(ptr (%[\w.]+),ptr [^,]+,ptr [^,]+,i1 [^)]+\)',hybrid,text)
 s=re.sub(r'define [^\n]+\{\n.*?\n}',body,s,flags=re.S)
 if count[0]:
  s+='\ndeclare void @clyth_test_parameter_store(ptr,ptr,ptr)\ndeclare void @clyth_test_static_parameter(ptr,ptr,ptr,i1)\n';out=b/(src.stem+'-param.ll');out.write_text(s);subprocess.run(cc+['-c',str(out),'-o',str(src.with_suffix('.o'))],check=True,capture_output=True)
s=b/'clyth_mecc_runtime.c';text=s.read_text().split('\n#include <stdio.h>\nstatic size_t parameter_attempts')[0];has_static='void clyth_static_hybrid_local(' in text
text+='''
#include <stdio.h>
static size_t parameter_attempts,parameter_nonnull,parameter_static;
void clyth_test_parameter_store(void*o,void*s,void*t){++parameter_attempts;if(t)++parameter_nonnull;clyth_estate_store(o,s,t);}
__attribute__((destructor))static void param_report(void){fprintf(stderr,"PARAMETER_AUDIT {\\"attempts\\":%zu,\\"nonnull\\":%zu,\\"staticBorrowBindings\\":%zu}\\n",parameter_attempts,parameter_nonnull,parameter_static);}
'''
if has_static:text+='void clyth_test_static_parameter(void*s,void*p,void*t,bool b){++parameter_attempts;if(st_probe(p))++parameter_static;else if(t)++parameter_nonnull;clyth_static_hybrid_local(s,p,t,b);}\n'
s.write_text(text)
