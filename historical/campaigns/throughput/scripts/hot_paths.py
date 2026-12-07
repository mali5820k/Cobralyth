#!/usr/bin/env python3
"""CFG reachability with only the benchmark's nonnull receiver fact supplied.

Unknown branches remain live. This is diagnostic evidence, never a compiler
legality rule; no block is discarded merely because of its name.
"""
import argparse,hashlib,json,re
from pathlib import Path
p=argparse.ArgumentParser()
for n in ['baseline','candidate','out']:p.add_argument('--'+n,type=Path,required=True)
a=p.parse_args();rows=[]
for lane,root in [('baseline',a.baseline),('candidate',a.candidate)]:
 for family in ['map','set']:
  for unit in (root/family).glob('unit-*.opt.ll'):
   for m in re.finditer(r'^define [^\n]*@(raw_probe|normal_probe)\([^\n]*\n(.*?)^}',unit.read_text(),re.M|re.S):
    body=m[2];blocks={};label=None;known={}
    for line in body.splitlines():
     found=re.match(r'^([\w.]+):',line)
     if found:label=found[1];blocks[label]=[]
     elif label:blocks[label].append(line)
     fact=re.search(r'(%[\w.]+) = icmp (eq|ne) ptr %arg\.0, null',line)
     if fact:known[fact[1]]=fact[2]=='ne'
    assert known,(lane,family,m[1],'expected explicit receiver guard')
    seen=set();todo=['entry']
    while todo:
     block=todo.pop()
     if block in seen:continue
     seen.add(block)
     for line in blocks[block]:
      branch=re.search(r'br i1 (%[\w.]+), label %([\w.]+), label %([\w.]+)',line)
      if branch and branch[1] in known:todo.append(branch[2] if known[branch[1]] else branch[3])
      elif line.strip().startswith(('br ','switch ')):todo.extend(re.findall(r'label %([\w.]+)',line))
    text='\n'.join(line for block in seen for line in blocks[block])
    row=dict(lane=lane,family=family,function=m[1],optimized_unit_sha256=hashlib.sha256(unit.read_bytes()).hexdigest(),reachable_blocks=len(seen),total_blocks=len(blocks),calls=re.findall(r'\bcall\b[^\n]*@([^ (]+)',text),stores=len(re.findall(r'^\s*store ',text,re.M)),pending_loads=len(re.findall(r'load ptr, ptr @clyth_exception_pending',text)))
    if lane=='candidate':assert not row['calls'] and row['stores']==row['pending_loads']==0,row
    rows.append(row)
assert len(rows)==8
a.out.write_text(json.dumps(dict(status='PASS',assumption='Exact benchmark receiver is nonnull; all other branches remain conservative.',scope='Union of reachable hit/miss/probe paths, not whole-function counts. Cold null exceptions remain in the complete function.',rows=rows),indent=2))
print(json.dumps(rows,indent=2))
