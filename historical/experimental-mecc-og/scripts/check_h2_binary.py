#!/usr/bin/env python3
"""Check an already-built H2 binary and strict teardown audit. No throughput timing."""
from pathlib import Path
import argparse,json,os,signal,socket,subprocess
from validate_h2 import fresh_client,audit,eviction,pipelined
from h2_client import Client
from validate_language import digest

def main():
 p=argparse.ArgumentParser();p.add_argument('--server',type=Path,required=True);p.add_argument('--work',type=Path,required=True);p.add_argument('--requests',type=int,default=10);p.add_argument('--full',action='store_true');a=p.parse_args();w=a.work.resolve();w.mkdir(parents=True,exist_ok=True);sock=socket.socket();sock.bind(('127.0.0.1',0));port=sock.getsockname()[1];sock.close();logpath=w/'server.log';result={'schemaVersion':1,'serverSha256':digest(a.server),'requests':a.requests,'benchmarkRun':False,'status':'RUNNING'}
 try:
  with logpath.open('w') as log:
   proc=subprocess.Popen([str(a.server.resolve()),str(port)],env=dict(os.environ,CLYTH_OG_AUDIT='1'),stdout=log,stderr=subprocess.STDOUT)
   try:
    c=fresh_client(proc,port,logpath)
    if a.full:
     for n in [0,0,20,40,0]:c.request(n)
     c.close();c=Client(port);eviction(c);c.close();c=Client(port);pipelined(c,16);c.close()
     for _ in range(4):
      c=Client(port)
      for n in range(a.requests):c.request([0,20,40][n%3])
      c.close()
     result['fullProtocolGate']=True
    else:
     for _ in range(a.requests):c.request(0)
     c.close()
    result['responses']='PASS';proc.send_signal(signal.SIGTERM);code=proc.wait(timeout=15);result['exitCode']=code;assert code==0,logpath.read_text()
   finally:
    if proc.poll() is None:proc.kill();proc.wait()
  result['runtimeAudit']=audit(logpath.read_text());result['status']='PASS'
 except Exception as error:
  result.update(status='FAIL',reason=str(error))
  if logpath.exists():
   import re
   rows=re.findall(r'OG_AUDIT (\{[^\n]+\})',logpath.read_text())
   if rows:result['runtimeAudit']=json.loads(rows[-1])
 (w/'h2-binary-check.json').write_text(json.dumps(result,indent=2)+'\n');print(json.dumps(result,indent=2));return result['status']!='PASS'
if __name__=='__main__':raise SystemExit(main())
