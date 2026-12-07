#!/usr/bin/env python3
"""OG target determinism from ONE fixed production-hosted generator.
This is NOT self-host convergence: neither generated target is used as a generator.
"""
from pathlib import Path
import argparse,datetime,json,os,re,subprocess,time
from convergence import ROOT,sha,source_snapshot
from validate_language import og_runtime_evidence

def main():
 p=argparse.ArgumentParser();p.add_argument('--compiler',type=Path,required=True);p.add_argument('--zig',type=Path,required=True);p.add_argument('--work',type=Path,required=True);p.add_argument('--expected-source-sha');p.add_argument('--build-timeout',type=int,default=1800);a=p.parse_args();w=a.work.resolve();w.mkdir(parents=True,exist_ok=False);snapshot=source_snapshot()
 if a.expected_source_sha:assert snapshot['sha256']==a.expected_source_sha,'source freeze mismatch before generation'
 stamp=datetime.datetime.now(datetime.timezone.utc).strftime('%Y%m%dT%H%M%S%fZ');resultfile=ROOT/'og/results'/('target-equivalence-'+stamp+'.json')
 env=dict(os.environ,CLYTH_HOME=str(ROOT),CLYTH_DISTRIBUTION_ROOT=str(ROOT),CLYTH_ZIG=str(a.zig.resolve()),CLYTH_CORE_IR='1',CLYTH_PRODUCTION_LTO='off',CLYTH_KEEP_TEMP='1',CLYTH_OWNERSHIP_MODE='og',CLYTH_OG_ACCOUNTING='0',CLYTH_OG_AUDIT='1',CLYTH_STATIC_OWNERSHIP_DEBUG='0',CLYTH_EXPERIMENT_STATIC_TYPES='',CLYTH_EXPERIMENT_STATIC_OWNERS='')
 for k,n in [('CLYTH_ZIG_CC','zig-c.sh'),('CLYTH_ZIG_CXX','zig-c++.sh'),('CLYTH_ZIG_AR','zig-ar.sh')]:env[k]=str(ROOT/'scripts'/n)
 result={'schemaVersion':1,'status':'RUNNING','scope':'Fixed production-hosted generator -> OG targets at j1 and j4; NOT self-host convergence','actualOgSelfHostConvergence':'NOT TESTED BY THIS SCRIPT','generatorSha256':sha(a.compiler),'sourceFreezeSha256':snapshot['sha256'],'builds':[]}
 def save():(w/'progress.json').write_text(json.dumps(result,indent=2)+'\n')
 try:
  for jobs in [1,4]:
   out=w/('target-j'+str(jobs));out.mkdir();row={'jobs':jobs};result['builds'].append(row);save();start=time.monotonic()
   with (out/'build.log').open('w') as f:q=subprocess.run([str(a.compiler.resolve()),'build',str(ROOT/'compiler/clyth/bootstrap-v1/cmd/clyth/main.clyth'),'--mecc=true','-j'+str(jobs),'-o',str(out/'clyth')],cwd=ROOT,env=env,stdout=f,stderr=subprocess.STDOUT,timeout=a.build_timeout)
   row.update(buildSeconds=time.monotonic()-start,buildReturnCode=q.returncode);log=(out/'build.log').read_text();assert q.returncode==0,(jobs,log[-3000:]);row['modeEvidence']=og_runtime_evidence(log)
   build=Path(re.findall(r'temporary build directory:\s*(.+)',log)[-1].strip());row['units']={p.name:sha(p) for p in sorted(build.glob('*.ll')) if not p.name.endswith('.native.ll')};assert row['units'],'no LLVM units'
   stripped=out/'stripped';subprocess.run(['objcopy','--strip-debug',str(out/'clyth'),str(stripped)],check=True,timeout=120);row.update(binarySha256=sha(out/'clyth'),strippedSha256=sha(stripped))
   try:
    q=subprocess.run([str(out/'clyth'),'--core-ir-self-test'],cwd=ROOT,env=env,capture_output=True,text=True,timeout=120);text=q.stdout+q.stderr;row['coreSelfTestReturnCode']=q.returncode;row['coreSelfTestExit']='PASS' if q.returncode==0 else 'FAIL'
   except subprocess.TimeoutExpired:text='Core self-test TIMEOUT';row.update(coreSelfTestReturnCode=124,coreSelfTestExit='FAIL')
   (out/'core-self-test.log').write_text(text);audits=re.findall(r'OG_AUDIT (\{[^\n]+\})',text);row['runtimeAudit']=json.loads(audits[-1]) if audits else None
   row['coreSelfTestCleanup']='PASS' if row['runtimeAudit'] and all(row['runtimeAudit'].get(k,0)==0 for k in ['liveEntities','liveRegions','dynamicGuards']) else 'FAIL'
   save();print('target-j'+str(jobs),'GENERATED',len(row['units']),'Core exit',row['coreSelfTestExit'],'cleanup',row['coreSelfTestCleanup'],flush=True)
  rows=result['builds'];result['exactLLVM']='PASS' if rows[0]['units']==rows[1]['units'] else 'FAIL';result['strippedExecutable']='PASS' if rows[0]['strippedSha256']==rows[1]['strippedSha256'] else 'FAIL';result['sameSource']=source_snapshot()['sha256']==snapshot['sha256'];result['fixedGeneratorTargetEquivalence']='PASS' if result['exactLLVM']==result['strippedExecutable']=='PASS' and result['sameSource'] else 'FAIL'
  result['status']='PASS' if result['fixedGeneratorTargetEquivalence']=='PASS' and all(r['coreSelfTestExit']==r['coreSelfTestCleanup']=='PASS' for r in rows) else 'FAIL'
 except Exception as error:result.update(status='FAIL',reason=str(error))
 save()
 with resultfile.open('x') as f:f.write(json.dumps(result,indent=2)+'\n')
 print('fixed-generator target equivalence',result.get('fixedGeneratorTargetEquivalence','FAIL'),'overall',result['status'],str(resultfile),flush=True);return result['status']!='PASS'
if __name__=='__main__':raise SystemExit(main())
