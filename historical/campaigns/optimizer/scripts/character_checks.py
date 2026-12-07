#!/usr/bin/env python3
import argparse,os,subprocess,json,re
from pathlib import Path
p=argparse.ArgumentParser();p.add_argument('--compiler',type=Path,required=True);p.add_argument('--zig',type=Path,required=True);p.add_argument('--out',type=Path,required=True);a=p.parse_args();r=Path(__file__).resolve().parents[2];d=a.out.resolve();d.mkdir(parents=True,exist_ok=True);rows=[]
for flag in ['0','1']:
 for name in ['character_core','web_token_correctness']:
  label=name+'-'+flag;dump=d/label;dump.mkdir(exist_ok=True);exe=d/(label+'.bin')
  e=dict(os.environ,CLYTH_HOME=str(r),CLYTH_DISTRIBUTION_ROOT=str(r),CLYTH_ZIG=str(a.zig.resolve()),CLYTH_CORE_IR='1',CLYTH_PRODUCTION_LTO='off',CLYTH_CORE_CHARACTER_LITERALS=flag,CLYTH_CORE_IR_DUMP=str(dump),CLYTH_CORE_IR_STATS='1')
  with (d/(label+'.log')).open('w') as f:subprocess.run([a.compiler.resolve(),'build',r/'optimizer/tests'/(name+'.clyth'),'--mecc=true','-j4','-o',exe],cwd=r,env=e,stdout=f,stderr=subprocess.STDOUT,check=True)
  x=subprocess.run([exe],capture_output=True,timeout=30);assert x.returncode==0,(label,x.returncode,x.stderr)
  symbols=['byte_digit','byte_space','byte_escape','byte_high'] if name=='character_core' else ['web_token']
  for symbol in symbols:
   core=dump/(symbol+'.final.core');assert core.exists()==(flag=='1'),(label,symbol)
   if core.exists():assert '= copy ' not in core.read_text(),symbol
  rows.append({'name':label,'status':'PASS','all_256_byte_values':True,'core_admitted':flag=='1'})
  print(label,'PASS',flush=True)
(d/'results.json').write_text(json.dumps({'status':'PASS','rows':rows},indent=2))
