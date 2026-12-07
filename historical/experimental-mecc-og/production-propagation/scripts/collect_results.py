#!/usr/bin/env python3
"""Preserve concise evidence only; no binaries, generated LLVM or large logs."""
import argparse,csv,hashlib,json,re,shutil,tarfile
from pathlib import Path
ROOT=Path(__file__).resolve().parents[3]
p=argparse.ArgumentParser();p.add_argument('--work',type=Path,required=True);p.add_argument('--input-archive',type=Path,required=True);a=p.parse_args();w=a.work.resolve();out=ROOT/'og/production-propagation/results';out.mkdir(exist_ok=True)
files={'baseline-hosted-audit':'baseline-audit/result.json','batch1-hosted-audit':'batch1-hosted-audit/result.json','batch6-hosted-audit':'batch6-hosted-audit/result.json','final-hosted-audit':'batch7-hosted-audit/result.json','required-reproducer':'required-reproducer/result.json','final-focused':'final-focused/language-validation.json','final-negative':'final-negative/language-validation.json','final-regressions':'final-regressions/batch.json','final-native-balance':'final-all-native-balance/native-allocation-validation.json','baseline-controls':'baseline-controls/language-validation.json','baseline-native-balance':'baseline-native-balance/native-allocation-validation.json','sanitizers':'final-asan/results.json','production-equivalence':'final-production-equivalence/production-equivalence.json','production-convergence':'production-convergence.json','target-determinism':'final-target-determinism/result.json','core-self-test':'core-self-test.json','accounted-hosted-audit':'accounted-hosted-audit/result.json'}
for name,path in files.items():
 source=w/path
 if source.exists():shutil.copyfile(source,out/(name+'.json'))
rows=[]
for label,name in [('baseline','baseline-audit'),('batch1','batch1-hosted-audit'),('batch6','batch6-hosted-audit'),('batch7','batch7-hosted-audit'),('accounted','accounted-hosted-audit')]:
 path=w/name/'result.json'
 if path.exists():
  d=json.load(path.open());v=d['audit'];rows.append(dict(batch=label,liveEntities=v['liveEntities'],liveRegions=v['liveRegions'],guards=v['dynamicGuards'],metadataOperations=v['metadataOperations'],cleanupRegionVisits=v['cleanupRegionsVisited'],status=d['status']))
with (out/'compiler-audits.csv').open('w') as f:
 writer=csv.DictWriter(f,fieldnames=list(rows[0]));writer.writeheader();writer.writerows(rows)
base=json.load((w/'baseline-native-balance/native-allocation-validation.json').open());candidate=json.load((w/'final-all-native-balance/native-allocation-validation.json').open());b={x['case']:x for x in base['rows']};comparison=[]
for x in candidate['rows']:
 before=b[x['case']];ba=before.get('nativeAllocationAudit',{});ca=x.get('nativeAllocationAudit',{});br=before.get('runtimeAudit') or {};cr=x.get('runtimeAudit') or {}
 comparison.append(dict(case=x['case'],baselineNativeAllocations=ba.get('allocations'),candidateNativeAllocations=ca.get('allocations'),baselineNativeLive=ba.get('live'),candidateNativeLive=ca.get('live'),baselineEntitiesCreated=br.get('entitiesCreated',0),candidateEntitiesCreated=cr.get('entitiesCreated',0),baselineMetadataOperations=br.get('metadataOperations',0),candidateMetadataOperations=cr.get('metadataOperations',0),baselineStatus=before['status'],candidateStatus=x['status']))
with (out/'fixture-comparison.csv').open('w') as f:
 writer=csv.DictWriter(f,fieldnames=list(comparison[0]));writer.writeheader();writer.writerows(comparison)
(out/'fixture-comparison.json').write_text(json.dumps({'scope':'Same source fixtures, OG mode, accounting markers disabled. An absent runtime audit means no OG runtime activation; native allocation accounting remains independent. Not an H2 benchmark.', 'rows':comparison},indent=2)+'\n')
with tarfile.open(a.input_archive) as tar:
 original={m.name.split('/',1)[1]:tar.extractfile(m).read() for m in tar.getmembers() if m.isfile() and '/' in m.name}
changed=[]
for name,data in original.items():
 current=ROOT/name
 if current.is_file() and current.read_bytes()!=data and (name.startswith('compiler/') or name.startswith('og/scripts/')):changed.append(name)
frozen=['og/runtime/og_runtime.c','og/runtime/og_runtime.h','compiler/clyth/bootstrap-v1/internal/compiler/core/og_ownership.clyth','compiler/clyth/bootstrap-v1/internal/compiler/core/og_entry_source.clyth','compiler/clyth/bootstrap-v1/internal/compiler/core/core_return_storage.clyth']
def body(s):
 start=s.index('bool og_source_trivial_cleanup(');opening=s.index('{',start);level=1;i=opening+1
 while level:
  if s[i]=='{':level+=1
  elif s[i]=='}':level-=1
  i+=1
 return s[start:i]
path='compiler/clyth/bootstrap-v1/internal/compiler/core/og_source.clyth'
invariants={name:(ROOT/name).read_bytes()==original[name] for name in frozen};invariants['og_source_trivial_cleanup']=body((ROOT/path).read_text())==body(original[path].decode());invariants['Go bootstrap sources']=all((ROOT/name).read_bytes()==data for name,data in original.items() if name.startswith('compiler/go/') and (ROOT/name).is_file())
(out/'source-invariants.json').write_text(json.dumps({'inputArchiveSha256':hashlib.sha256(a.input_archive.read_bytes()).hexdigest(),'unchanged':invariants,'changedCompilerAndSharedTestScripts':changed},indent=2)+'\n')
plans=[]
for line in (w/'batch7-og-host.log').read_text().splitlines():
 if line.startswith('CLYTH_OG_RETURN_PLAN '):plans.append(line)
(out/'compiler-return-admission.json').write_text(json.dumps({'scope':'Compile-time native producer eligibility; zero native caller sites is not end-to-end static transport','plans':plans},indent=2)+'\n')
print(json.dumps({'changedFiles':changed,'invariants':invariants,'compilerAudits':len(rows),'fixtureComparisons':len(comparison)}))
