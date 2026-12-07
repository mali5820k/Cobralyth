#!/usr/bin/env python3
"""Check native terminal cleanup on an uncaught implicit language exception."""
from pathlib import Path
import argparse,hashlib,json,os,re,subprocess,sys
ROOT=Path(__file__).resolve().parents[3];sys.path.insert(0,str(ROOT/'og/scripts'))
from paired_h2 import relink_allocations
p=argparse.ArgumentParser();p.add_argument('--compiler',type=Path,required=True);p.add_argument('--zig',type=Path,required=True);p.add_argument('--work',type=Path,required=True);a=p.parse_args();w=a.work.resolve();w.mkdir(parents=True,exist_ok=True)
env=dict(os.environ,CLYTH_HOME=str(ROOT),CLYTH_DISTRIBUTION_ROOT=str(ROOT),CLYTH_ZIG=str(a.zig.resolve()),CLYTH_CORE_IR='1',CLYTH_PRODUCTION_LTO='off',CLYTH_KEEP_TEMP='1',CLYTH_OWNERSHIP_MODE='og',CLYTH_OG_AGGREGATE_ENTRY='1',CLYTH_OG_ACCOUNTING='0',CLYTH_OG_AUDIT='1',CLYTH_STATIC_OWNERSHIP_DEBUG='0',CLYTH_EXPERIMENT_STATIC_TYPES='',CLYTH_EXPERIMENT_STATIC_OWNERS='')
for k,n in [('CLYTH_ZIG_CC','zig-c.sh'),('CLYTH_ZIG_CXX','zig-c++.sh'),('CLYTH_ZIG_AR','zig-ar.sh')]:env[k]=str(ROOT/'scripts'/n)
r=dict(scope='Uncaught implicit-null exceptional cleanup of certified native objects',status='FAIL',compilerSha256=hashlib.sha256(a.compiler.read_bytes()).hexdigest())
try:
 q=subprocess.run([str(a.compiler.resolve()),'build',str(ROOT/'og/aggregate-copy/tests/null_exception_cleanup.clyth'),'--mecc=true','-j4','-o',str(w/'original')],cwd=ROOT,env=env,capture_output=True,text=True,timeout=300);text=q.stdout+q.stderr;(w/'build.log').write_text(text);assert q.returncode==0,text;assert 'CLYTH_OG_ENTRY_CERTIFIED' in text,text
 build=Path(re.findall(r'temporary build directory:\s*(.+)',text)[-1]);r['instrumentation']=relink_allocations(build,a.zig.resolve(),w/'instrumented')
 q=subprocess.run([str(w/'instrumented')],env=env,capture_output=True,text=True,timeout=60);text=q.stdout+q.stderr;(w/'run.log').write_text(text);r['exitCode']=q.returncode;assert q.returncode!=0,'exception unexpectedly returned successfully';assert 'NullPointerException' in text,text
 matches=re.findall(r'ALLOC_AUDIT (\{[^\n]+\})',text);assert matches,'allocator audit missing';audit=json.loads(matches[-1]);r['nativeAllocationAudit']=audit;assert audit['live']==audit['bytes']==0 and audit['allocations']==audit['frees'],audit;r['status']='PASS'
except Exception as e:r['reason']=str(e)
(w/'terminal-cleanup.json').write_text(json.dumps(r,indent=2)+'\n');print(json.dumps(r));raise SystemExit(r['status']!='PASS')
