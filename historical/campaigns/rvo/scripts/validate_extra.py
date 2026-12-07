#!/usr/bin/env python3
"""Focused ecosystem/runtime regression gates for storage forwarding."""
import argparse,json,os,subprocess,time
from pathlib import Path
p=argparse.ArgumentParser();p.add_argument('--compiler',type=Path,required=True);p.add_argument('--zig',type=Path,required=True);p.add_argument('--out',type=Path,required=True);a=p.parse_args();r=Path(__file__).resolve().parents[2];b=a.out.resolve();b.mkdir(parents=True,exist_ok=True);rows=[];env=dict(os.environ,CLYTH_HOME=str(r),CLYTH_DISTRIBUTION_ROOT=str(r),CLYTH_ZIG=str(a.zig.resolve()),CLYTH_CORE_IR='1',CLYTH_PRODUCTION_LTO='off')
def run(name,cmd,timeout=600):
 start=time.monotonic()
 with (b/(name+'.log')).open('w') as f:x=subprocess.run([str(v) for v in cmd],env=env,cwd=r,stdout=f,stderr=subprocess.STDOUT,timeout=timeout)
 row={'name':name,'seconds':time.monotonic()-start,'exit_code':x.returncode,'status':'PASS' if x.returncode==0 else 'FAIL'};rows.append(row);(b/'results.json').write_text(json.dumps({'rows':rows},indent=2));print(name,row['status'],flush=True);assert x.returncode==0,(name,(b/(name+'.log')).read_text()[-3000:])
cc=r/'scripts/zig-c.sh';up=r/'ecosystem/upstream/yyjson/src'
run('upstream-object',[cc,'-c',up/'yyjson.c','-o',b/'yyjson.o'])
for stem in ['yyjson','json_mutable']:
 run(stem+'-oracle',[cc,'-I',up,r/'ecosystem/tests'/(stem+'_oracle.c'),b/'yyjson.o','-o',b/(stem+'-oracle')])
 run(stem+'-native',[a.compiler.resolve(),'build',r/'ecosystem/tests'/(stem+'_cli.clyth'),'--mecc=true','-j4','-o',b/(stem+'-native')])
for name,stem in [('json_differential','yyjson'),('json_utf8_differential','yyjson'),('json_mutable_differential','json_mutable')]:run(name,['python3',r/'ecosystem/tests'/(name+'.py'),'--native',b/(stem+'-native'),'--oracle',b/(stem+'-oracle'),'--out',b/(name+'.json')])
run('ecosystem-runtime',['python3',r/'ecosystem/tests/build_final_checks.py','--compiler',a.compiler.resolve(),'--zig',a.zig.resolve(),'--out',b/'ecosystem'])
c=r/'module-src/runtime/concurrency/c-binding'
run('native-threading-build',[cc,'-pthread','-I',c/'include',r/'release/tests/native_pool_stress.c',*sorted((c/'src').glob('*.c')),'-o',b/'threading'])
run('native-threading-stress',[b/'threading'],120)
(b/'results.json').write_text(json.dumps({'status':'PASS','rows':rows,'scope':'Strict/raw-number yyjson differential and Unicode/mutation controls, JSON concurrency, web protocol, retained UI and raylib controls, native pool shutdown/cleanup stress. No ASan/TSan claim.'},indent=2))
