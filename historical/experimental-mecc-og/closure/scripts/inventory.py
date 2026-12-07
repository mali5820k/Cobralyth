#!/usr/bin/env python3
"""Attribute every generated dynamic guard-capable call site, never infer execution counts."""
import argparse,collections,json,re
from pathlib import Path
p=argparse.ArgumentParser();p.add_argument('--build',type=Path,required=True);p.add_argument('--output',type=Path,required=True);p.add_argument('--compiler-log',type=Path);a=p.parse_args()
reasons={
'og_bind_borrow':'slot-generation-alias-or-backing-unclosed',
'clyth_estate_store':'aggregate-slot-lifetime-or-backing-unclosed',
'clyth_estate_copy':'aggregate-copy-borrow-endpoint-unclosed',
'clyth_estate_copy_init':'aggregate-copy-borrow-endpoint-unclosed',
'clyth_estate_foreign_acquire':'foreign-or-return-borrow-endpoint-unclosed',
'og_borrow_begin':'borrow-endpoint-unclosed',
'og_foreign_borrow':'foreign-borrow-endpoint-unclosed'}
rows=[]
for path in sorted(a.build.glob('unit-*.ll')):
 function='';pending=''
 for n,line in enumerate(path.read_text().splitlines(),1):
  m=re.match(r'define .*?@([^ (]+)\(',line)
  if m:function=m[1]
  if line.startswith('}'):function=''
  if '; OG_GUARD_REASON ' in line:pending=line.split('; OG_GUARD_REASON ',1)[1]
  m=re.search(r'\bcall\b.*?@('+('|'.join(re.escape(x) for x in reasons))+r')\((.*)\)',line)
  if not m:continue
  callee,args=m.groups();reason=pending or reasons[callee];pending=''
  # Null replacement ends a slot, and cannot acquire a target borrow.
  if callee in ('clyth_estate_store','og_bind_borrow') and re.search(r', ptr null\s*$',args):continue
  rows.append(dict(unit=path.name,line=n,function=function,callee=callee,reason=reason))
allocations=[];functions=[]
if a.compiler_log:
 for line in a.compiler_log.read_text().splitlines():
  for prefix,items in [('CLYTH_OG_CLOSURE_ALLOCATION ',allocations),('CLYTH_OG_CLOSURE_FUNCTION ',functions)]:
   if line.startswith(prefix):items.append(json.loads(line[len(prefix):]))
result=dict(schemaVersion=1,scope='Generated call sites, NOT executed guards/request',sites=rows,guardSiteReasons=dict(collections.Counter(x['reason'] for x in rows)),allocations=allocations,allocationFailures=dict(collections.Counter(x['reason'] for x in allocations if x['transport']!='static')),functions=functions)
a.output.parent.mkdir(parents=True,exist_ok=True);a.output.write_text(json.dumps(result,indent=2)+'\n');print(json.dumps({k:result[k] for k in ('scope','guardSiteReasons','allocationFailures')},indent=2))
