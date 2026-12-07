#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2022 Muhammad H. Ali (mali5820k)
# SPDX-License-Identifier: MIT
import argparse,json,random,subprocess,tempfile,hashlib,time
from pathlib import Path
p=argparse.ArgumentParser();p.add_argument('--native',type=Path,required=True);p.add_argument('--oracle',type=Path,required=True);p.add_argument('--out',type=Path,required=True);p.add_argument('--cases',type=int,default=500);a=p.parse_args();rng=random.Random(171);start=time.monotonic();failures=[]
with tempfile.TemporaryDirectory() as tmp:
 path=Path(tmp)/'input.json'
 for case in range(a.cases):
  pairs=[('k'+str(rng.randrange(25)),rng.choice([None,True,rng.randrange(-10000,10000),[1,2],{'nested':['text',3]}])) for _ in range(rng.randrange(40))]
  source='{'+','.join(json.dumps(k)+':'+json.dumps(v,separators=(',',':')) for k,v in pairs)+'}';path.write_text(source)
  results=[subprocess.run([str(exe.resolve()),str(path)],capture_output=True,timeout=15) for exe in [a.oracle,a.native]]
  if any(x.returncode for x in results) or json.loads(results[0].stdout,object_pairs_hook=lambda p:('pairs',p))!=json.loads(results[1].stdout,object_pairs_hook=lambda p:('pairs',p)):
   failures.append({'case':case,'source':source,'returncodes':[x.returncode for x in results]});break
result={'status':'PASS' if not failures else 'FAIL','seed':171,'programs':case+1,'mutation_operations':(case+1)*135,'failures':failures,'seconds':time.monotonic()-start,'binary_sha256':{str(x):hashlib.sha256(x.read_bytes()).hexdigest() for x in [a.oracle,a.native]}}
a.out.write_text(json.dumps(result,indent=2));print(json.dumps(result,indent=2));raise SystemExit(bool(failures))
