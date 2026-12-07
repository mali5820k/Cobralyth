#!/usr/bin/env python3
"""Inspect a named function through the production LLVM O2 backend."""
import argparse,json,os,re,subprocess
from pathlib import Path
p=argparse.ArgumentParser();p.add_argument('--before',type=Path,required=True);p.add_argument('--after',type=Path,required=True);p.add_argument('--symbol',required=True);p.add_argument('--zig',type=Path,required=True);p.add_argument('--out',type=Path,required=True);a=p.parse_args();r=Path(__file__).resolve().parents[2];a.out.mkdir(parents=True,exist_ok=True);rows=[]
for lane,log in [('before',a.before),('after',a.after)]:
 d=Path(re.findall(r'temporary build directory: (.+)',log.read_text())[-1]);units=list(d.glob('*.ll'));pattern=r'^define [^\n]*@'+re.escape(a.symbol)+r'\([^\n]*\).*?\{\n(.*?)^}'
 hits=[(f,re.search(pattern,f.read_text(),re.M|re.S)) for f in units];hits=[(f,m) for f,m in hits if m and 'available_externally' not in m.group(0).splitlines()[0]];assert len(hits)==1,(lane,len(hits));f,m=hits[0];raw=m.group(0)
 opt=a.out/(lane+'.ll');subprocess.run([r/'scripts/zig-c.sh','-S','-emit-llvm',f,'-o',opt],env=dict(os.environ,CLYTH_ZIG=str(a.zig.resolve()),CLYTH_PRODUCTION_LTO='off'),check=True)
 m=re.search(pattern,opt.read_text(),re.M|re.S);assert m;body=m.group(0);(a.out/(lane+'-function.txt')).write_text(body+'\n')
 def metrics(s):return {'instructions':sum(x.startswith('  ') and not x.lstrip().startswith(';') for x in s.splitlines()),'calls':re.findall(r'\bcall\b[^\n]*?@([^ (]+)\(',s),'bytes':len(s)}
 rows.append({'lane':lane,'symbol':a.symbol,'raw':metrics(raw),'optimized':metrics(body)})
(a.out/'results.json').write_text(json.dumps({'status':'PASS','rows':rows},indent=2));print(json.dumps(rows,indent=2))
