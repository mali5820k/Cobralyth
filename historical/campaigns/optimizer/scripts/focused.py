#!/usr/bin/env python3
import argparse,os,subprocess,json,re,hashlib
from pathlib import Path
p=argparse.ArgumentParser();p.add_argument('--compiler',type=Path,required=True);p.add_argument('--zig',type=Path,required=True);p.add_argument('--out',type=Path,required=True);p.add_argument('--disabled',action='store_true');a=p.parse_args();r=Path(__file__).resolve().parents[2];d=a.out.resolve();d.mkdir(parents=True,exist_ok=True);(d/'core').mkdir(exist_ok=True)
e=dict(os.environ,CLYTH_HOME=str(r),CLYTH_DISTRIBUTION_ROOT=str(r),CLYTH_ZIG=str(a.zig.resolve()),CLYTH_CORE_IR='1',CLYTH_PRODUCTION_LTO='off',CLYTH_KEEP_TEMP='1',CLYTH_CORE_IR_DUMP=str(d/'core'),CLYTH_CORE_IR_STATS='1',CLYTH_CORE_IR_DISABLE='observation-window' if a.disabled else '')
with (d/'build.log').open('w') as f:x=subprocess.run([a.compiler.resolve(),'build',r/'optimizer/tests/observation_windows.clyth','--mecc=true','-j4','-o',d/'test'],cwd=r,env=e,stdout=f,stderr=subprocess.STDOUT)
if x.returncode:print((d/'build.log').read_text()[-6000:]);raise SystemExit(x.returncode)
x=subprocess.run([d/'test'],capture_output=True,timeout=30);assert x.returncode==0,(x.returncode,x.stdout,x.stderr)
positive=['read_then_write','branch_after','loop_read_then_write','match_advance','array_then_write'];negative=['write_then_read','loop_alias','branch_before','array_write_then_read','unknown_then_read','foreign_write_then_read']
rows=[]
for n in positive+negative:
 f=d/'core'/(n+'.final.core')
 if not f.exists():
  assert n in ['unknown_then_read','foreign_write_then_read'] and 'CLYTH_CORE_REJECT '+n in (d/'build.log').read_text(),n
  rows.append({'function':n,'core_fallback':True});continue
 s=f.read_text();copies=len(re.findall(r'= copy ',s));rows.append({'function':n,'copy_nodes':copies,'live_core_instructions':sum(' = ' in x for x in s.splitlines())})
 assert copies==(1 if a.disabled or n in negative else 0),(n,copies)
units=Path(re.findall(r'temporary build directory: (.+)',(d/'build.log').read_text())[-1]);text='\n'.join(f.read_text() for f in units.glob('*.ll'));bodies={n:b for n,b in re.findall(r'^define [^\n]*?@([^ (]+)\([^\n]*\).*?\{\n(.*?)^}',text,re.M|re.S)}
for row in rows:
 b=bodies[row['function']];row.update(llvm_instructions=sum(x.startswith('  ') for x in b.splitlines()),string_copy_calls=b.count('call ptr @.clyth.string.copy('),malloc_calls=b.count('call ptr @malloc('),free_calls=b.count('call void @free('))
(d/'results.json').write_text(json.dumps({'status':'PASS','disabled':a.disabled,'compiler_sha256':hashlib.sha256(a.compiler.read_bytes()).hexdigest(),'rows':rows},indent=2));print(json.dumps(rows,indent=2))
