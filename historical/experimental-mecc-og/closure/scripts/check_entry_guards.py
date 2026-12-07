#!/usr/bin/env python3
"""Mechanical check for the duration-only pointer-return regression fixture."""
from pathlib import Path
import argparse,json,re
p=argparse.ArgumentParser();p.add_argument('--ir',type=Path,required=True);p.add_argument('--output',type=Path,required=True);a=p.parse_args();text=a.ir.read_text();rows=[]
for name,expected in [('project',0),('choose',0)]:
 m=re.search(r'^define .*?@'+name+r'\([^\n]*\) \{\n(.*?)^}',text,re.M|re.S)
 if not m:raise SystemExit('missing '+name)
 calls=len(re.findall(r'call void @og_bind_borrow\(',m[1]));rows.append(dict(function=name,entryGuardCalls=calls,expected=expected));assert calls==expected,rows[-1]
a.output.write_text(json.dumps(dict(status='PASS',rows=rows),indent=2)+'\n');print('entry guard checks PASS')
