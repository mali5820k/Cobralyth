#!/usr/bin/env python3
"""Bounded same-source compiler convergence, isolated by ownership mode."""
from pathlib import Path
import argparse,datetime,hashlib,json,os,re,subprocess,time
from validate_language import og_runtime_evidence
ROOT=Path(__file__).resolve().parents[2]
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def source_snapshot():
 paths=set()
 for d in ['compiler/clyth','module-src','og/runtime']:
  for p in (ROOT/d).rglob('*'):
   if p.is_file() and p.suffix in ['.clyth','.c','.h','.json']:paths.add(p)
 for name in ['zig-c.sh','zig-c++.sh','zig-ar.sh']:
  paths.add(ROOT/'scripts'/name)
 files={str(p.relative_to(ROOT)):sha(p) for p in sorted(paths)}
 return {'sha256':hashlib.sha256(json.dumps(files,sort_keys=True,separators=(',',':')).encode()).hexdigest(),'files':files}
def main():
 p=argparse.ArgumentParser();p.add_argument('--compiler',type=Path,required=True);p.add_argument('--zig',type=Path,required=True);p.add_argument('--work',type=Path,required=True);p.add_argument('--mode',choices=['production','og'],default='production');p.add_argument('--build-timeout',type=int,default=1800);p.add_argument('--self-test-timeout',type=int,default=120);a=p.parse_args()
 work=a.work.resolve();work.mkdir(parents=True,exist_ok=False);stamp=datetime.datetime.now(datetime.timezone.utc).strftime('%Y%m%dT%H%M%S%fZ');resultpath=ROOT/'og/results'/('convergence-'+a.mode+'-'+stamp+'.json');resultpath.parent.mkdir(exist_ok=True)
 source=source_snapshot();(work/'source-files.json').write_text(json.dumps(source,indent=2)+'\n')
 env=dict(os.environ,CLYTH_HOME=str(ROOT),CLYTH_DISTRIBUTION_ROOT=str(ROOT),CLYTH_ZIG=str(a.zig.resolve()),CLYTH_CORE_IR='1',CLYTH_PRODUCTION_LTO='off',CLYTH_KEEP_TEMP='1',CLYTH_OWNERSHIP_MODE='og' if a.mode=='og' else '',CLYTH_OG_ACCOUNTING='0',CLYTH_OG_AUDIT='1' if a.mode=='og' else '',CLYTH_EXPERIMENT_STATIC_TYPES='',CLYTH_EXPERIMENT_STATIC_OWNERS='',CLYTH_STATIC_OWNERSHIP_DEBUG='0')
 for key,name in [('CLYTH_ZIG_CC','zig-c.sh'),('CLYTH_ZIG_CXX','zig-c++.sh'),('CLYTH_ZIG_AR','zig-ar.sh')]:env[key]=str(ROOT/'scripts'/name)
 result={'schemaVersion':1,'status':'RUNNING','mode':a.mode,'startedUtc':datetime.datetime.now(datetime.timezone.utc).isoformat(),'sourceFreezeSha256':source['sha256'],'sourceFileCount':len(source['files']),'inputCompilerSha256':sha(a.compiler),'settings':{'core':True,'llvm':'O2','lto':False,'mecc':True},'builds':[]}
 def save():
  (work/'progress.json').write_text(json.dumps(result,indent=2)+'\n')
 try:
  compiler=a.compiler.resolve()
  for name,jobs in [('stage2',4),('fixed-j1',1),('fixed-j4',4)]:
   out=work/name;out.mkdir();start=time.monotonic();row={'name':name,'jobs':jobs};result['builds'].append(row);save()
   with (out/'build.log').open('w') as f:q=subprocess.run([str(compiler),'build',str(ROOT/'compiler/clyth/bootstrap-v1/cmd/clyth/main.clyth'),'--mecc=true','-j'+str(jobs),'-o',str(out/'clyth')],cwd=ROOT,env=env,stdout=f,stderr=subprocess.STDOUT,timeout=a.build_timeout)
   row.update(buildReturnCode=q.returncode,buildSeconds=time.monotonic()-start)
   log=(out/'build.log').read_text();assert q.returncode==0,(name,'build failed',log[-4000:])
   if a.mode=='og':
    row['modeEvidence']=og_runtime_evidence(log)
    audits=re.findall(r'OG_AUDIT (\{[^\n]+\})',log);row['generatorShutdownAudit']=json.loads(audits[-1]) if audits else None
    assert row['generatorShutdownAudit'] is not None,'missing actual OG generator shutdown audit'
    assert all(row['generatorShutdownAudit'].get(k,-1)==0 for k in ['liveEntities','liveRegions','dynamicGuards']),'actual OG generator did not reach zero-live shutdown'
   else:assert 'CLYTH_OG_SELECTED' not in log,'OG unexpectedly selected for production'
   q=subprocess.run([str(out/'clyth'),'--core-ir-self-test'],cwd=ROOT,env=env,capture_output=True,text=True,timeout=a.self_test_timeout);(out/'core-self-test.log').write_text(q.stdout+q.stderr);row['coreSelfTest']='PASS' if q.returncode==0 else 'FAIL';assert q.returncode==0,(name,'Core self-test',q.stdout,q.stderr)
   if a.mode=='og':
    audits=re.findall(r'OG_AUDIT (\{[^\n]+\})',q.stdout+q.stderr);row['coreShutdownAudit']=json.loads(audits[-1]) if audits else None
    assert row['coreShutdownAudit'] is not None and all(row['coreShutdownAudit'].get(k,-1)==0 for k in ['liveEntities','liveRegions','dynamicGuards']),'Core self-test did not reach zero-live shutdown'
   paths=re.findall(r'temporary build directory:\s*(.+)',log);assert paths,'missing retained LLVM build';build=Path(paths[-1].strip());units={p.name:sha(p) for p in sorted(build.glob('*.ll')) if not p.name.endswith('.native.ll')};assert units,'no LLVM units'
   stripped=out/'stripped';subprocess.run(['objcopy','--strip-debug',str(out/'clyth'),str(stripped)],check=True,timeout=120)
   row.update(binarySha256=sha(out/'clyth'),strippedSha256=sha(stripped),units=units,totalSeconds=time.monotonic()-start,status='PASS');save();print(name,'PASS',len(units),flush=True)
   if name=='stage2':compiler=out/'clyth'
  assert all(r['units']==result['builds'][0]['units'] for r in result['builds']),'exact LLVM convergence mismatch'
  assert len({r['strippedSha256'] for r in result['builds']})==1,'stripped binary convergence mismatch'
  after=source_snapshot();assert after['sha256']==source['sha256'],'source inputs changed during convergence'
  result.update(status='PASS',sameSource=True,exactUnits=len(result['builds'][0]['units']),j1j4='PASS',strippedExecutable='PASS')
 except Exception as error:result.update(status='FAIL',reason=str(error),sameSource=source_snapshot()['sha256']==source['sha256'])
 result['finishedUtc']=datetime.datetime.now(datetime.timezone.utc).isoformat();save()
 with resultpath.open('x') as f:f.write(json.dumps(result,indent=2)+'\n')
 print(result['mode'],result['status'],result.get('reason',''),str(resultpath),flush=True);return result['status']!='PASS'
if __name__=='__main__':raise SystemExit(main())
