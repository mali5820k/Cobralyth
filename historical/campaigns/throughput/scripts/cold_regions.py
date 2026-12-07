#!/usr/bin/env python3
"""Diagnostic lower bound: named exceptional successors, no proof used by compiler."""
import re,json,argparse,collections
from pathlib import Path
p=argparse.ArgumentParser();p.add_argument('directory',type=Path);p.add_argument('--out',type=Path,required=True);a=p.parse_args();rows=[]
for f in a.directory.glob('*.ll'):
 if f.name.endswith('.native.ll'):continue
 for m in re.finditer(r'^define [^\n]*@([^ (]+)[^\n]*\{\n.*?^\}',f.read_text(),re.M|re.S):
  name=m[1];body=m[0];blocks={};label=None
  for line in body.splitlines():
   n=re.match(r'^([\w.]+):',line)
   if n:label=n[1];blocks[label]=[]
   elif label is not None:blocks[label].append(line)
  if not blocks:continue
  reachable=set();todo=[next(iter(blocks))]
  while todo:
   b=todo.pop()
   if b in reachable or b not in blocks:continue
   reachable.add(b)
   for line in blocks[b]:
    if line.strip().startswith(('br ','switch ')):
     todo.extend(x for x in re.findall(r'label %([\w.]+)',line) if not x.startswith(('exception.call','nullref.fail')))
  total=sum(sum(len(x)+1 for x in v) for v in blocks.values());hot=sum(sum(len(x)+1 for x in blocks[b]) for b in reachable)
  if total>50000:rows.append(dict(unit=f.name,function=name,total_bytes=total,normal_reachable_bytes=hot,named_exception_only_bytes=total-hot,blocks=len(blocks),normal_blocks=len(reachable)))
rows.sort(key=lambda x:-x['named_exception_only_bytes']);a.out.write_text(json.dumps({'scope':'Named exceptional edge suppression is a diagnostic lower bound; Core-numbered null edges are not classified here. Not a compiler legality proof.','functions':rows},indent=2));print(json.dumps(rows[:10],indent=2))
