#!/usr/bin/env python3
"""Executable OG ownership contracts. Never calls a missing OG mode a PASS."""
from pathlib import Path
import argparse,hashlib,json,os,re,subprocess,time

ROOT=Path(__file__).resolve().parents[2]
LEGACY_RC_PATTERNS={
 '1.x sustaining ownership count':r'(?:size_t\s+sustaining\b|->sustaining\b)',
 '1.x collapse engine':r'\b(?:estate_collapse|estate_enqueue)\s*\(',
 '1.x threaded foreign-borrow counter':r'\bforeign_borrows\b',
 'reference-count field':r'\b(?:refcount|ref_count|owner_count|owner_refs|strong_count)\b',
}

def digest(path):return hashlib.sha256(path.read_bytes()).hexdigest()
def invoke(command,env,log,timeout):
 start=time.monotonic()
 try:
  q=subprocess.run([str(x) for x in command],env=env,cwd=ROOT,capture_output=True,text=True,timeout=timeout)
  code=q.returncode;text=q.stdout+q.stderr
 except subprocess.TimeoutExpired as e:
  code=124;text=(e.stdout or b'').decode(errors='replace') if isinstance(e.stdout,bytes) else (e.stdout or '')
  text+='\nTIMEOUT\n'
 log.write_text(text);return code,text,time.monotonic()-start

def og_runtime_evidence(log):
 if not re.search(r'\bCLYTH_OG_SELECTED\b',log):raise AssertionError('compiler did not confirm CLYTH_OG_SELECTED')
 matches=re.findall(r'temporary build directory:\s*(.+)',log)
 if not matches:raise AssertionError('kept build directory unavailable; cannot establish OG runtime selection')
 build=Path(matches[-1].strip());runtime=build/'clyth_mecc_runtime.c'
 if re.search(r'^CLYTH_OG_SELECTED clyth-archive\s*$',log,re.M):
  archive=Path(os.environ.get('CLYTH_OG_RUNTIME_ARCHIVE',''))
  if not archive.is_file() or runtime.exists():
   raise AssertionError('Clyth archive selection requires the pinned archive and no generated C OG runtime')
  return dict(runtimeSha256=digest(archive),marker='clyth-archive',selection='CLYTH_OG_SELECTED')
 if not runtime.exists():raise AssertionError('generated runtime missing: '+str(runtime))
 text=runtime.read_text()
 if not re.search(r'^\s*#\s*define\s+CLYTH_MECC_OG_RUNTIME\s+1\b',text,re.M):raise AssertionError('OG runtime marker missing')
 bad=[name for name,pattern in LEGACY_RC_PATTERNS.items() if re.search(pattern,text)]
 if bad:raise AssertionError('OG contains forbidden legacy runtime implementation: '+', '.join(bad))
 return dict(runtimeSha256=digest(runtime),legacyRcPatterns=[],marker='CLYTH_MECC_OG_RUNTIME=1',selection='CLYTH_OG_SELECTED')

def static_evidence(ir,functions,dynamic=False):
 s=ir.read_text();result={}
 for name in functions:
  m=re.search(r'^define [^\n]*@'+re.escape(name)+r'\([^\n]*\)[^\n]*\{\n(.*?)^}',s,re.M|re.S)
  if not m:raise AssertionError('missing required static function '+name)
  calls=re.findall(r'\bcall\b[^\n]*@((?:og_|clyth_og_|clyth_ec_|ec_|clyth_estate_)[A-Za-z0-9_]+)\(',m[1]);result[name]=calls
  if dynamic and not calls:raise AssertionError('unresolved '+name+' lacks required runtime ownership transport')
  if not dynamic and calls:raise AssertionError('statically solved '+name+' still calls runtime ownership operations: '+', '.join(calls))
 return result

def function_call_evidence(ir,requirements,maximums=None):
 text=ir.read_text();result={}
 for name in dict.fromkeys([*requirements,*(maximums or {})]):
  required=requirements.get(name,{})
  match=re.search(r'^define [^\n]*@'+re.escape(name)+r'\([^\n]*\)[^\n]*\{\n(.*?)^}',text,re.M|re.S)
  if not match:raise AssertionError('missing function '+name)
  result[name]={}
  for callee,minimum in required.items():
   count=len(re.findall(r'\bcall\b[^\n]*@'+re.escape(callee)+r'\(',match[1]));result[name][callee]=count
   if count<minimum:raise AssertionError(name+' requires '+str(minimum)+' calls to '+callee+', found '+str(count))
  for callee,maximum in (maximums or {}).get(name,{}).items():
   count=len(re.findall(r'\bcall\b[^\n]*@'+re.escape(callee)+r'\(',match[1]));result[name][callee]=count
   if count>maximum:raise AssertionError(name+' allows at most '+str(maximum)+' calls to '+callee+', found '+str(count))
 return result

def symbolic_loop_evidence(ir,requirements):
 text=ir.read_text();result={}
 for name,expected in requirements.items():
  match=re.search(r'^define [^\n]*@'+re.escape(name)+r'\([^\n]*\)[^\n]*\{\n(.*?)^}',text,re.M|re.S)
  if not match:raise AssertionError('missing symbolic-loop function '+name)
  body=match[1]
  markers=len(re.findall(r'^\s*; OG_SHAPE_LOOP prefix-suffix successor=',body,re.M))
  labels=re.findall(r'^(while\.cond\.[0-9]+):',body,re.M)
  # A comment alone is not enough. Require an ordinary loop header with an
  # entry and backedge, rather than an occurrence-expanded straight-line body.
  loop_headers=sum(len(re.findall(r'br label %'+re.escape(label)+r'\b',body))>=2 for label in labels)
  if markers!=expected or loop_headers<expected:
   raise AssertionError(f'{name}: expected {expected} symbolic loops; markers={markers}, backedge headers={loop_headers}')
  result[name]={'markers':markers,'backedgeHeaders':loop_headers}
 return result

def main():
 p=argparse.ArgumentParser();p.add_argument('--compiler',type=Path,required=True);p.add_argument('--baseline',type=Path);p.add_argument('--zig',type=Path,required=True);p.add_argument('--work',type=Path,required=True);p.add_argument('--case',action='append',default=[]);p.add_argument('--timeout',type=int,default=300);p.add_argument('--manifest',type=Path,default=ROOT/'og/tests/language/cases.json');a=p.parse_args()
 work=a.work.resolve();work.mkdir(parents=True,exist_ok=True)
 manifest=a.manifest.resolve();cases=json.loads(manifest.read_text())['cases']
 if a.case:
  missing=set(a.case)-{c['name'] for c in cases}
  if missing:p.error('unknown cases: '+', '.join(sorted(missing)))
  cases=[c for c in cases if c['name'] in a.case]
 env=dict(os.environ,CLYTH_HOME=str(ROOT),CLYTH_DISTRIBUTION_ROOT=str(ROOT),CLYTH_ZIG=str(a.zig.resolve()),CLYTH_CORE_IR='1',CLYTH_PRODUCTION_LTO='off',CLYTH_KEEP_TEMP='1',CLYTH_STATIC_OWNERSHIP_DEBUG='0',CLYTH_OG_AUDIT='1',CLYTH_EXPERIMENT_STATIC_TYPES='',CLYTH_EXPERIMENT_STATIC_OWNERS='')
 for key,n in [('CLYTH_ZIG_CC','zig-c.sh'),('CLYTH_ZIG_CXX','zig-c++.sh'),('CLYTH_ZIG_AR','zig-ar.sh')]:env[key]=str(ROOT/'scripts'/n)
 rows=[];lanes=([('baseline',a.baseline.resolve(),'mecc1')] if a.baseline else [])+[('og',a.compiler.resolve(),'og')]
 for lane,compiler,mode in lanes:
  lane_env=dict(env,CLYTH_OWNERSHIP_MODE=mode)
  for case in cases:
   name=case['name'];src=manifest.parent/(name+'.clyth');out=work/(name+'-'+lane)
   row=dict(case=name,lane=lane,features=case['features'],compilerSha256=digest(compiler),sourceSha256=digest(src));rows.append(row)
   try:
    case_env=dict(lane_env,CLYTH_CORE_IR_STATS='1' if lane=='og' and case.get('requireBuildPatterns') else '')
    rc,log,seconds=invoke([compiler,'build',src,'--mecc=true','-j4','-o',out],case_env,work/(out.name+'-build.log'),a.timeout);row.update(buildReturnCode=rc,buildSeconds=seconds)
    expected_error=case.get('expectedBuildError')
    if expected_error is not None:
     if rc!=2 or not re.search(expected_error,log):
      raise AssertionError('expected source diagnostic, code '+str(rc)+': '+log[-2000:])
     if out.exists():raise AssertionError('diagnostic case produced an executable')
     if lane=='og':
      audits=re.findall(r'OG_AUDIT (\{[^\n]+\})',log)
      row['compilerAudit']=json.loads(audits[-1]) if audits else None
      if not row['compilerAudit'] or any(row['compilerAudit'].get(k)!=0 for k in ('liveEntities','liveRegions','dynamicGuards')):
       raise AssertionError('missing or nonzero compiler shutdown audit')
     if digest(src)!=row['sourceSha256']:raise AssertionError('fixture source changed during validation')
     row['status']='PASS'
    else:
     if rc!=0:raise AssertionError('build failed or unsupported, code '+str(rc)+': '+log[-2000:])
     if lane=='og':
      row['modeEvidence']=og_runtime_evidence(log)
      for pattern in case.get('requireBuildPatterns',[]):
       if not re.search(pattern,log):raise AssertionError('required compiler admission evidence missing: '+pattern)
      for pattern in case.get('forbidBuildPatterns',[]):
       if re.search(pattern,log):raise AssertionError('forbidden native admission evidence: '+pattern)
      row['buildPatterns']=case.get('requireBuildPatterns',[])
     if lane=='og' and (case.get('requireStaticFunctions') or case.get('requireDynamicFunctions') or case.get('requireFunctionCalls') or case.get('maximumFunctionCalls') or case.get('requireSymbolicLoops')):
      ir=out.with_suffix('.ll');rc,text,_=invoke([compiler,'build',src,'--mecc=true','--emit-llvm-ir','-o',ir],case_env,work/(out.name+'-ir.log'),a.timeout)
      if rc!=0:raise AssertionError('IR build failed: '+text[-2000:])
      for pattern in case.get('requireBuildPatterns',[]):
       if not re.search(pattern,text):raise AssertionError('IR build admission evidence missing: '+pattern)
      if case.get('requireStaticFunctions'):row['staticFunctions']=static_evidence(ir,case['requireStaticFunctions'])
      if case.get('requireDynamicFunctions'):row['dynamicFunctions']=static_evidence(ir,case['requireDynamicFunctions'],dynamic=True)
      if case.get('requireFunctionCalls') or case.get('maximumFunctionCalls'):row['functionCalls']=function_call_evidence(ir,case.get('requireFunctionCalls',{}),case.get('maximumFunctionCalls'))
      if case.get('requireSymbolicLoops'):row['symbolicLoops']=symbolic_loop_evidence(ir,case['requireSymbolicLoops'])
     rc,text,seconds=invoke([out],case_env,work/(out.name+'-run.log'),60);row.update(runReturnCode=rc,runSeconds=seconds)
     if lane=='og':
      audits=re.findall(r'OG_AUDIT (\{[^\n]+\})',text)
      row['runtimeAudit']=json.loads(audits[-1]) if audits else None
      if row['runtimeAudit'] and any(row['runtimeAudit'].get(k,0) for k in ['liveEntities','liveRegions','dynamicGuards']):
       raise AssertionError('runtime ownership obligations remain at process exit: '+json.dumps(row['runtimeAudit']))
     if rc!=case.get('expectedRunCode',0):raise AssertionError('runtime contract failed, code '+str(rc)+': '+text[-2000:])
     for pattern in case.get('requireRunPatterns',[]):
      if not re.search(pattern,text):raise AssertionError('required runtime evidence missing: '+pattern)
     if digest(src)!=row['sourceSha256']:raise AssertionError('fixture source changed during validation')
     row['status']='PASS'
   except Exception as error:
    row['status']='BASELINE_DIFFERENCE' if lane=='baseline' and case.get('baselineComparison')=='observe-only' else 'FAIL';row['reason']=str(error)
   print(name,lane,row['status'],row.get('reason',''),flush=True)
   result=dict(schemaVersion=1,status='PASS' if all(x['status'] in ('PASS','BASELINE_DIFFERENCE') for x in rows) else 'FAIL',complete=False,rows=rows,note='Runtime marker and compiler selection are necessary evidence, not a proof by themselves of single-owner correctness. Dynamic runtime invariants require its native suite. No benchmark is run by this script.')
   (work/'language-validation.json').write_text(json.dumps(result,indent=2))
 result['complete']=True;result['selectedCases']=[c['name'] for c in cases];result['ogPassed']=sum(r['lane']=='og' and r['status']=='PASS' for r in rows);result['ogFailed']=sum(r['lane']=='og' and r['status']!='PASS' for r in rows)
 (work/'language-validation.json').write_text(json.dumps(result,indent=2));return 0 if result['status']=='PASS' else 1
if __name__=='__main__':raise SystemExit(main())
