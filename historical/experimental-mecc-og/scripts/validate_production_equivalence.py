#!/usr/bin/env python3
"""Verify the opt-in OG path does not alter default production LLVM fixtures."""
from pathlib import Path
import argparse,hashlib,json,os,subprocess
ROOT=Path(__file__).resolve().parents[2]
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def main():
 p=argparse.ArgumentParser();p.add_argument('--compiler',type=Path,required=True);p.add_argument('--baseline',type=Path,required=True);p.add_argument('--zig',type=Path,required=True);p.add_argument('--work',type=Path,required=True);p.add_argument('--manifest',type=Path,action='append');a=p.parse_args();w=a.work.resolve();w.mkdir(parents=True,exist_ok=True)
 env=dict(os.environ,CLYTH_HOME=str(ROOT),CLYTH_DISTRIBUTION_ROOT=str(ROOT),CLYTH_ZIG=str(a.zig.resolve()),CLYTH_CORE_IR='1',CLYTH_PRODUCTION_LTO='off',CLYTH_OWNERSHIP_MODE='',CLYTH_EXPERIMENT_STATIC_TYPES='',CLYTH_EXPERIMENT_STATIC_OWNERS='',CLYTH_STATIC_OWNERSHIP_DEBUG='0')
 rows=[];cases=[]
 for manifest in (a.manifest or [ROOT/'og/tests/language/cases.json']):
  cases.extend((manifest.resolve().parent,c) for c in json.loads(manifest.read_text())['cases'])
 for source_root,case in cases:
  name=case['name'];row={'case':name,'source':str((source_root/(name+'.clyth')).relative_to(ROOT)),'sourceSha256':sha(source_root/(name+'.clyth'))};rows.append(row)
  try:
   for lane,compiler in [('baseline',a.baseline),('candidate',a.compiler)]:
    out=w/(name+'-'+lane+'.ll');q=subprocess.run([str(compiler.resolve()),'build',str(source_root/(name+'.clyth')),'--mecc=true','--emit-llvm-ir','-o',str(out)],cwd=ROOT,env=env,capture_output=True,text=True,timeout=300);(w/(name+'-'+lane+'.log')).write_text(q.stdout+q.stderr)
    assert q.returncode==0,(lane,q.returncode,q.stdout+q.stderr)
    assert 'CLYTH_OG_SELECTED' not in q.stdout+q.stderr,'OG unexpectedly selected in production mode'
    row[lane+'Sha256']=sha(out)
   assert row['baselineSha256']==row['candidateSha256'],'LLVM differs'
   assert row['sourceSha256']==sha(source_root/(name+'.clyth')),'fixture source changed during comparison'
   row['status']='PASS'
  except Exception as e:row.update(status='FAIL',reason=str(e))
  print(name,row['status'],row.get('reason',''),flush=True)
 result={'schemaVersion':1,'status':'PASS' if all(r['status']=='PASS' for r in rows) else 'FAIL','compilerSha256':sha(a.compiler),'baselineSha256':sha(a.baseline),'ownershipMode':'default','rows':rows};(w/'production-equivalence.json').write_text(json.dumps(result,indent=2)+'\n');return result['status']!='PASS'
if __name__=='__main__':raise SystemExit(main())
