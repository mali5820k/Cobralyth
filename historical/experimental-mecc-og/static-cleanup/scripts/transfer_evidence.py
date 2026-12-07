#!/usr/bin/env python3
"""Check exact move decisions, including negative generation/publication cases."""
import argparse,json,re
from pathlib import Path
p=argparse.ArgumentParser();p.add_argument('--suite',type=Path,required=True);p.add_argument('--manifest',type=Path,required=True);p.add_argument('--output',type=Path,required=True);a=p.parse_args();rows=[]
for case in json.loads(a.manifest.read_text())['cases']:
 for function,callees in case.get('exactFunctionCalls',{}).items():
  text=(a.suite/(case['name']+'-og.ll')).read_text();m=re.search(r'^define [^\n]*@'+re.escape(function)+r'\([^\n]*\)[^\n]*\{\n(.*?)^}',text,re.M|re.S)
  for callee,expected in callees.items():
   actual=len(re.findall(r'\bcall\b[^\n]*@'+re.escape(callee)+r'\(',m[1])) if m else -1
   rows.append(dict(case=case['name'],function=function,callee=callee,expected=expected,actual=actual,status='PASS' if expected==actual else 'FAIL'))
result=dict(status='PASS' if rows and all(x['status']=='PASS' for x in rows) else 'FAIL',rows=rows);a.output.write_text(json.dumps(result,indent=2)+'\n');print(json.dumps(result,indent=2));raise SystemExit(result['status']!='PASS')
