#!/usr/bin/env python3
import argparse,http.client,json,signal,socket,subprocess,time
from pathlib import Path
p=argparse.ArgumentParser();p.add_argument('server');p.add_argument('--out',type=Path,required=True);a=p.parse_args();rows=[]
for workers in [0,1,4]:
 with socket.socket() as s:s.bind(('127.0.0.1',0));port=s.getsockname()[1]
 proc=subprocess.Popen([str(Path(a.server).resolve()),str(port),str(workers)],stdout=subprocess.PIPE,stderr=subprocess.PIPE)
 try:
  for _ in range(500):
   assert proc.poll() is None
   try:
    with socket.create_connection(('127.0.0.1',port),.1):pass
    break
   except OSError:time.sleep(.01)
  c=http.client.HTTPConnection('127.0.0.1',port,timeout=8)
  for path,status,ctype,custom in [('/plain',200,'text/plain; charset=utf-8',False),('/json',200,'application/json',False),('/plain',200,'text/plain; charset=utf-8',False),('/status',404,'text/plain; charset=utf-8',False),('/custom',200,'text/plain; charset=utf-8',True),('/plain',200,'text/plain; charset=utf-8',False),('/unsafe-type',200,'application/octet-stream',False),('/plain',200,'text/plain; charset=utf-8',False)]:
   c.request('GET',path);r=c.getresponse();assert r.status==status;assert r.read()==b'Hello, World!';assert r.getheader('Content-Type')==ctype;assert r.getheader('Content-Length')=='13';assert r.getheader('Connection')=='keep-alive';assert r.getheader('X-Custom')==('value' if custom else None);assert r.getheader('Injected') is None
  payload=b'retained\x00body:'+bytes(range(128));c.request('POST','/remember/retained%20parameter',payload,{'X-Test':'retained-header'});r=c.getresponse();assert r.read()==b'ok'
  for _ in range(12):c.request('GET','/plain');r=c.getresponse();assert r.read()==b'Hello, World!'
  c.request('GET','/recall');r=c.getresponse();assert r.read()==b'retained parameter:retained-header:'+payload;c.close()
  c=http.client.HTTPConnection('127.0.0.1',port,timeout=8);c.request('GET','/recall');r=c.getresponse();assert r.read()==b'retained parameter:retained-header:'+payload;c.close()
  for _ in range(50):
   with socket.create_connection(('127.0.0.1',port),5) as s:
    s.sendall(b'GET /raise HTTP/1.1\r\nHost: x\r\n\r\n')
    try:assert s.recv(1024)==b''
    except ConnectionResetError:pass
   c=http.client.HTTPConnection('127.0.0.1',port,timeout=8);c.request('GET','/plain');r=c.getresponse();assert r.status==200 and r.read()==b'Hello, World!';c.close()
  proc.send_signal(signal.SIGTERM);proc.wait(timeout=8);assert proc.returncode==0;_,err=proc.communicate();assert not err,err
  rows.append({'workers':workers,'status':'PASS','cache_key_and_custom_header_cases':8,'retained_body_header_parameter':'PASS across buffer resets and new connection','handler_exceptions_recovered':50,'shutdown':'PASS'})
 finally:
  if proc.poll() is None:proc.kill();proc.wait()
a.out.parent.mkdir(parents=True,exist_ok=True);a.out.write_text(json.dumps({'status':'PASS','configurations':rows},indent=2));print('PASS',len(rows))
