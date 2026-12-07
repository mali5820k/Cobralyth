#!/usr/bin/env python3
"""Compare selected return paths before/after identical O2 backend processing."""
import argparse,collections,json,os,re,subprocess
from pathlib import Path
p=argparse.ArgumentParser();p.add_argument('--before',type=Path,required=True);p.add_argument('--after',type=Path,required=True);p.add_argument('--zig',type=Path,required=True);p.add_argument('--out',type=Path,required=True);a=p.parse_args();r=Path(__file__).resolve().parents[2];b=a.out.resolve();b.mkdir(parents=True,exist_ok=True);rows=[];excerpts=[];targets=['named_string','written_string','wrapper_string','named_pair','named_text','named_array','nested_array','yy_write']
def body(s,n):
 m=re.search(r'^define [^\n]*@'+re.escape(n)+r'\([^\n]*\)[^\n]*\{\n.*?^}',s,re.M|re.S);return m[0] if m else ''
def calls(s):return dict(collections.Counter(re.findall(r'\bcall\s+[^\n]*?@([^ (]+)\(',s)))
for lane,root in [('before',a.before),('after',a.after)]:
 src=Path(re.findall(r'temporary build directory: (.+)',(root/'return_storage/build.log').read_text())[-1]);cache={}
 for target in targets:
  unit=next(f for f in sorted(src.glob('*.ll')) if body(f.read_text(),target));raw=body(unit.read_text(),target)
  if unit not in cache:
   opt=b/(lane+'-'+unit.name);subprocess.run([r/'scripts/zig-c.sh','-S','-emit-llvm',unit,'-o',opt],env=dict(os.environ,CLYTH_ZIG=str(a.zig.resolve()),CLYTH_PRODUCTION_LTO='off'),capture_output=True,check=True);cache[unit]=opt.read_text()
  optimized=body(cache[unit],target);assert optimized,(lane,target)
  rows.append({'lane':lane,'function':target,'raw_calls':calls(raw),'optimized_calls':calls(optimized),'raw_lines':len(raw.splitlines()),'optimized_lines':len(optimized.splitlines())})
  if target in ['named_string','named_pair','yy_write']:excerpts.append(lane+' '+target+'\n'+optimized)
for target in ['named_string','named_pair','named_array','yy_write']:
 before=next(x for x in rows if x['lane']=='before' and x['function']==target);after=next(x for x in rows if x['lane']=='after' and x['function']==target)
 assert sum(v for k,v in after['optimized_calls'].items() if 'memcpy' in k)<=sum(v for k,v in before['optimized_calls'].items() if 'memcpy' in k)
yb=next(x for x in rows if x['lane']=='before' and x['function']=='yy_write');ya=next(x for x in rows if x['lane']=='after' and x['function']=='yy_write');assert any('memcpy' in k for k in yb['optimized_calls']);assert not any('memcpy' in k for k in ya['optimized_calls']);assert ya['optimized_calls'].get('malloc',0)==0
(b/'results.json').write_text(json.dumps({'status':'PASS','production':'same Zig0.16 O2 backend, no LTO','rows':rows},indent=2));(b/'selected-excerpts.txt').write_text('\n\n'.join(excerpts));print(json.dumps({'status':'PASS','yy_write_before':yb,'yy_write_after':ya},indent=2))
