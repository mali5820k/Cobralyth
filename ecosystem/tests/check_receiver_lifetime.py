#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2022 Muhammad H. Ali (mali5820k)
# SPDX-License-Identifier: MIT
"""Owned string receiver regression with actual outstanding allocation counters."""
import argparse,hashlib,json,os,subprocess
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/'runtime-final/scripts'))
from heap_baseline import json_global_heap_only
p=argparse.ArgumentParser();p.add_argument('--compiler',type=Path,required=True);p.add_argument('--baseline',type=Path);p.add_argument('--zig',type=Path,required=True);p.add_argument('--out',type=Path,required=True);a=p.parse_args();r=Path(__file__).resolve().parents[2];b=a.out.resolve();b.mkdir(parents=True,exist_ok=True);home=b/'overlay'
subprocess.run(['python3',r/'ecosystem/tests/build_web_lifetime.py','--compiler',a.compiler.resolve(),'--zig',a.zig.resolve(),'--out',home,'--heap-stats'],check=True)
env=dict(os.environ,CLYTH_HOME=str(home),CLYTH_DISTRIBUTION_ROOT=str(home),CLYTH_ZIG=str(a.zig.resolve()),CLYTH_ZIG_CC=str(home/'heap-cc.py'),CLYTH_CORE_IR='1',CLYTH_PRODUCTION_LTO='off',CLYTH_CORE_NATIVE_OBSERVERS='0');rows=[];lanes=[]
if a.baseline:lanes.append(('baseline',a.baseline.resolve(),3))
lanes.append(('fixed',a.compiler.resolve(),0))
for name,compiler,expected in lanes:
 exe=b/name
 with (b/(name+'.log')).open('w') as log:subprocess.run([compiler,'build',r/'ecosystem/tests/owned_string_receiver.clyth','--mecc=true','-j4','-o',exe],env=env,stdout=log,stderr=subprocess.STDOUT,check=True)
 x=subprocess.run([exe],capture_output=True,timeout=30);row={'name':name,'exit_code':x.returncode,'stderr':x.stderr.decode(),'binary_sha256':hashlib.sha256(exe.read_bytes()).hexdigest()};rows.append(row);assert x.returncode==expected,row
 if name=='fixed':assert json_global_heap_only(row['stderr']),row
result={'status':'PASS','iterations':2048,'rows':rows};(b/'results.json').write_text(json.dumps(result,indent=2));print(json.dumps(result,indent=2))
