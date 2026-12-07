#!/usr/bin/env python3
"""Focused closed-entry copy/borrow validation. No H2 or compiler-zero claim."""
import argparse,hashlib,json,os,re,subprocess,time
from pathlib import Path
ROOT=Path(__file__).resolve().parents[3]
p=argparse.ArgumentParser();p.add_argument('--compiler',type=Path,required=True);p.add_argument('--zig',type=Path,required=True);p.add_argument('--work',type=Path,required=True);p.add_argument('--sanitizers',action='store_true');a=p.parse_args();w=a.work.resolve();w.mkdir(parents=True,exist_ok=True)
env=dict(os.environ,CLYTH_HOME=str(ROOT),CLYTH_DISTRIBUTION_ROOT=str(ROOT),CLYTH_ZIG=str(a.zig.resolve()),CLYTH_CORE_IR='1',CLYTH_PRODUCTION_LTO='off',CLYTH_OWNERSHIP_MODE='og',CLYTH_OG_AGGREGATE_ENTRY='1',CLYTH_OG_ENTRY_TRACE='0',CLYTH_OG_ACCOUNTING='0',CLYTH_OG_AUDIT='1',CLYTH_STATIC_OWNERSHIP_DEBUG='0',CLYTH_EXPERIMENT_STATIC_TYPES='',CLYTH_EXPERIMENT_STATIC_OWNERS='')
for k,n in [('CLYTH_ZIG_CC','zig-c.sh'),('CLYTH_ZIG_CXX','zig-c++.sh'),('CLYTH_ZIG_AR','zig-ar.sh')]:env[k]=str(ROOT/'scripts'/n)
rows=[]
def run(name,cmd):
 began=time.monotonic()
 with (w/(name+'.log')).open('w') as f:q=subprocess.run(list(map(str,cmd)),cwd=ROOT,env=env,stdout=f,stderr=subprocess.STDOUT,timeout=1800)
 rows.append(dict(step=name,code=q.returncode,seconds=time.monotonic()-began));(w/'validation.json').write_text(json.dumps(dict(complete=False,rows=rows),indent=2)+'\n')
 if q.returncode:raise RuntimeError(name+' failed; see '+str(w/(name+'.log')))
manifest=ROOT/'og/aggregate-copy/tests/cases.json'
try:
 run('core-self-test',[a.compiler.resolve(),'--core-ir-self-test'])
 run('language',['python','og/scripts/validate_language.py','--compiler',a.compiler.resolve(),'--zig',a.zig.resolve(),'--manifest',manifest,'--work',w/'language'])
 run('native-balance',['python','og/scripts/validate_native_allocations.py','--build-logs',w/'language','--zig',a.zig.resolve(),'--manifest',manifest,'--work',w/'native-balance'])
 source=ROOT/'og/aggregate-copy/tests/value_copy_index_backedge.clyth';ir=w/'minimal.ll'
 run('emit-minimal',[a.compiler.resolve(),'build',source,'--mecc=true','--emit-llvm-ir','-o',ir])
 text=ir.read_text();functions={}
 for name in ['main','make_result','initialize_first','initialize_second']:
  m=re.search(r'^define [^\n]*@'+name+r'\([^\n]*\)[^\n]*\{\n(.*?)^}',text,re.M|re.S);assert m,'missing '+name
  calls=re.findall(r'\bcall\b[^\n]*@((?:og_|clyth_estate_)[A-Za-z0-9_]+)\(',m[1]);functions[name]=calls;assert not calls,(name,calls)
 assert len(set(re.findall(r'^@(clyth\.og\.entry\.owner\.\d+) = common',text,re.M)))==3
 (w/'mechanical.json').write_text(json.dumps(dict(status='PASS',functions=functions,constructionSlots=3,sourceSha256=hashlib.sha256(source.read_bytes()).hexdigest()),indent=2)+'\n')
 if a.sanitizers:run('asan',['python','og/scripts/asan_native.py','--suite',w/'language','--work',w/'asan','--zig',a.zig.resolve(),'--iterations','100','--cases','value_copy_index_backedge','copied_return_view','nested_value_views','growing_indexed_views','unique_pointer_composition','call_duration_backing','local_owner_preserved'])
 result=dict(status='PASS',complete=True,compilerSha256=hashlib.sha256(a.compiler.read_bytes()).hexdigest(),scope='Focused compiler/copy/native-cleanup tests, not whole compiler zero-live or OG convergence',rows=rows)
except Exception as e:result=dict(status='FAIL',complete=True,reason=str(e),rows=rows)
(w/'validation.json').write_text(json.dumps(result,indent=2)+'\n');print(json.dumps(result));raise SystemExit(result['status']!='PASS')
