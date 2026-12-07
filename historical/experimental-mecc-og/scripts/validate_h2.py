#!/usr/bin/env python3
"""Correctness/stress only. Does not run throughput timing or a load benchmark."""
from pathlib import Path
import argparse,json,os,re,socket,subprocess,time
from h2_client import Client,frame,headers
from validate_language import og_runtime_evidence,digest
ROOT=Path(__file__).resolve().parents[2]

from wire import fresh_client, eviction, pipelined, audit

def main():
 p=argparse.ArgumentParser();p.add_argument('--compiler',type=Path,required=True);p.add_argument('--zig',type=Path,required=True);p.add_argument('--work',type=Path,required=True);p.add_argument('--requests',type=int,default=100);a=p.parse_args();w=a.work.resolve();w.mkdir(parents=True,exist_ok=True)
 env=dict(os.environ,CLYTH_HOME=str(ROOT),CLYTH_DISTRIBUTION_ROOT=str(ROOT),CLYTH_ZIG=str(a.zig.resolve()),CLYTH_CORE_IR='1',CLYTH_PRODUCTION_LTO='off',CLYTH_OWNERSHIP_MODE='og',CLYTH_KEEP_TEMP='1',CLYTH_STATIC_OWNERSHIP_DEBUG='0',CLYTH_OG_AUDIT='1',CLYTH_EXPERIMENT_STATIC_TYPES='')
 for key,n in [('CLYTH_ZIG_CC','zig-c.sh'),('CLYTH_ZIG_CXX','zig-c++.sh'),('CLYTH_ZIG_AR','zig-ar.sh')]:env[key]=str(ROOT/'scripts'/n)
 results=dict(schemaVersion=1,status='RUNNING',compilerSha256=digest(a.compiler),benchmarkRun=False,rows=[])
 try:
  for name in ['reentrant','server']:
   exe=w/name;q=subprocess.run([str(a.compiler.resolve()),'build',str(ROOT/'og/tests/h2'/(name+'.clyth')),'--mecc=true','-j4','-o',str(exe)],env=env,capture_output=True,text=True,timeout=600);log=q.stdout+q.stderr;(w/(name+'-build.log')).write_text(log);assert q.returncode==0,(name,log[-3000:]);evidence=og_runtime_evidence(log);results['rows'].append(dict(name=name,modeEvidence=evidence,build='PASS'))
   if name=='reentrant':
    q=subprocess.run([str(exe)],env=env,capture_output=True,text=True,timeout=60);(w/'reentrant-run.log').write_text(q.stdout+q.stderr);assert q.returncode==0,(q.returncode,q.stdout,q.stderr);results['rows'][-1]['run']='PASS';results['rows'][-1]['runtimeAudit']=audit(q.stdout+q.stderr)
  sock=socket.socket();sock.bind(('127.0.0.1',0));port=sock.getsockname()[1];sock.close();logpath=w/'server-run.log'
  with logpath.open('w') as log:
   proc=subprocess.Popen([str(w/'server'),str(port)],env=env,stdout=log,stderr=subprocess.STDOUT)
   try:
    c=fresh_client(proc,port,logpath)
    for n in (0,0,20,40,0):c.request(n)
    c.close();results['rows'].append(dict(name='headers',run='PASS'))
    c=Client(port);eviction(c);c.close();results['rows'].append(dict(name='pending-dynamic-eviction',run='PASS'))
    c=Client(port);pipelined(c,16);c.close();results['rows'].append(dict(name='pipelined16-correctness',run='PASS'))
    for cycle in range(4):
     c=Client(port)
     for n in range(a.requests):c.request((0,20,40)[n%3])
     c.close()
    results['rows'].append(dict(name='repeated-connect-close-header-stress',run='PASS',connections=4,requests=4*a.requests))
    proc.terminate();code=proc.wait(timeout=15);assert code==0,(code,logpath.read_text());results['rows'].append(dict(name='graceful-shutdown',run='PASS'))
   finally:
    if proc.poll() is None:proc.kill();proc.wait()
  results['runtimeOutput']=logpath.read_text()[-5000:];results['runtimeAudit']=audit(logpath.read_text());results['status']='PASS'
 except Exception as error:results.update(status='FAIL',reason=str(error))
 (w/'h2-correctness.json').write_text(json.dumps(results,indent=2));print(json.dumps(results,indent=2));return 0 if results['status']=='PASS' else 1
if __name__=='__main__':raise SystemExit(main())
