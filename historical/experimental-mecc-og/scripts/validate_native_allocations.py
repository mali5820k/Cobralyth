#!/usr/bin/env python3
"""Instrument static fixtures' native allocations; runtime Entity audits cannot see these."""
from pathlib import Path
import argparse,bisect,hashlib,json,os,re,subprocess
from paired_h2 import relink_allocations
ROOT=Path(__file__).resolve().parents[2]
def allocation_attribution(executable,text,stats):
 """Attribute every live allocation without changing the zero-live gate."""
 symbols=[]
 output=subprocess.run(['nm','-n',str(executable)],check=True,capture_output=True,text=True).stdout
 for line in output.splitlines():
  parts=line.split()
  if len(parts)==3 and parts[1] in ('t','T','w','W'):
   symbols.append((int(parts[0],16),parts[2]))
 addresses=[address for address,_ in symbols];rows=[]
 for pointer,size,caller in re.findall(r'^ALLOC_LIVE (\S+) (\d+) (0x[0-9a-fA-F]+)$',text,re.M):
  pc=int(caller,16);index=bisect.bisect_right(addresses,pc-1)-1
  row={'pointer':pointer,'bytes':int(size),'returnAddress':caller}
  if index>=0:row.update(symbol=symbols[index][1],symbolOffset=pc-symbols[index][0])
  rows.append(row)
 assert len({r['pointer'] for r in rows})==len(rows),'duplicate live allocation records'
 assert len(rows)==stats['live'] and sum(r['bytes'] for r in rows)==stats['bytes'],'incomplete allocation attribution'
 return rows
def main():
 p=argparse.ArgumentParser();p.add_argument('--build-logs',type=Path,required=True);p.add_argument('--zig',type=Path,required=True);p.add_argument('--work',type=Path,required=True);p.add_argument('--case',action='append',default=[]);p.add_argument('--manifest',type=Path,default=ROOT/'og/tests/language/cases.json');p.add_argument('--trace-allocations',action='store_true',help='Attribute every live allocation; does not relax the balance gate');a=p.parse_args();w=a.work.resolve();w.mkdir(parents=True,exist_ok=True);rows=[]
 evidence_path=a.build_logs/'language-validation.json'
 evidence=json.loads(evidence_path.read_text()) if evidence_path.exists() else None
 for c in json.loads(a.manifest.read_text())['cases']:
  if not (c.get('requireStaticFunctions') or c.get('requireNativeAllocationBalance')) or a.case and c['name'] not in a.case:continue
  name=c['name'];row={'case':name};rows.append(row)
  try:
   text=(a.build_logs/(name+'-og-build.log')).read_text();row['buildLogSha256']=hashlib.sha256(text.encode()).hexdigest();build=Path(re.findall(r'temporary build directory:\s*(.+)',text)[-1].strip());exe=w/name
   archive=None
   if re.search(r'^CLYTH_OG_SELECTED clyth-archive\s*$',text,re.M):
    archive=Path(os.environ['CLYTH_OG_RUNTIME_ARCHIVE']).resolve()
    if evidence is not None:
     matches=[r for r in evidence['rows'] if r.get('case')==name and r.get('lane')=='og']
     assert len(matches)==1,'missing or ambiguous compiler runtime evidence'
     expected=matches[0].get('modeEvidence',{}).get('runtimeSha256')
     assert expected and hashlib.sha256(archive.read_bytes()).hexdigest()==expected,'relink runtime differs from the built fixture'
   row['instrumentation']=relink_allocations(build,a.zig.resolve(),exe,runtime_archive=archive,trace_allocations=a.trace_allocations)
   q=subprocess.run([str(exe)],env=dict(os.environ,CLYTH_OG_AUDIT='1'),capture_output=True,text=True,timeout=60);text=q.stdout+q.stderr;(w/(name+'-run.log')).write_text(text);row['runReturnCode']=q.returncode;assert q.returncode==c.get('expectedRunCode',0),text
   matches=re.findall(r'ALLOC_AUDIT (\{[^\n]+\})',text);assert matches,'native allocator audit missing';row['nativeAllocationAudit']=json.loads(matches[-1]);audits=re.findall(r'OG_AUDIT (\{[^\n]+\})',text);row['runtimeAudit']=json.loads(audits[-1]) if audits else None;stats=row['nativeAllocationAudit']
   if a.trace_allocations:row['nativeAllocationAttribution']=allocation_attribution(exe,text,stats)
   assert stats['live']==0 and stats['bytes']==0,stats;assert stats['allocations']==stats['frees'],stats
   row['status']='PASS'
  except Exception as e:row.update(status='FAIL',reason=str(e))
  print(name,row['status'],row.get('reason',''),flush=True)
 result={'schemaVersion':1,'status':'PASS' if rows and all(r['status']=='PASS' for r in rows) else 'FAIL','method':'Inherited test-only native allocator interception and relink. No runtime source modification. Require zero native live allocations and balanced allocation/free events at process exit for statically solved fixtures.','rows':rows};(w/'native-allocation-validation.json').write_text(json.dumps(result,indent=2)+'\n');return result['status']!='PASS'
if __name__=='__main__':raise SystemExit(main())
