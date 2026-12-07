#!/usr/bin/env python3
"""Socket-level protocol regression: real framework routes, bounded close/shutdown."""
import argparse,concurrent.futures,json,os,signal,socket,subprocess,time,threading
from pathlib import Path
p=argparse.ArgumentParser();p.add_argument('server');p.add_argument('--out',type=Path,required=True);p.add_argument('--workers',type=int,default=4);a=p.parse_args();rows=[]
with socket.socket() as s:s.bind(('127.0.0.1',0));port=s.getsockname()[1]
proc=subprocess.Popen([str(Path(a.server).resolve()),str(port),str(a.workers)],stdout=subprocess.PIPE,stderr=subprocess.PIPE)
def connect():return socket.create_connection(('127.0.0.1',port),5)
def receive(s,pending=b''):
 data=pending
 while b'\r\n\r\n' not in data:
  part=s.recv(8192);assert part,'early EOF';data+=part
 head,data=data.split(b'\r\n\r\n',1);lines=head.split(b'\r\n');headers={k.lower():v.strip() for k,v in (x.split(b':',1) for x in lines[1:])};length=int(headers[b'content-length'])
 while len(data)<length:
  part=s.recv(8192);assert part,'short body';data+=part
 return int(lines[0].split()[1]),data[:length],headers,data[length:]
def request(path='/plaintext',body=b'',extra=b'',close=True):return b'POST '+path.encode()+b' HTTP/1.1\r\nHost: localhost\r\nContent-Length: '+str(len(body)).encode()+b'\r\n'+extra+(b'Connection: close\r\n' if close else b'')+b'\r\n'+body
try:
 for _ in range(500):
  assert proc.poll() is None
  try:s=connect();s.close();break
  except OSError:time.sleep(.01)
 valid=b'GET /plaintext HTTP/1.1\r\nHost: localhost\r\n\r\n'
 for width in [1,2,7,23]:
  with connect() as s:
   for i in range(0,len(valid),width):s.sendall(valid[i:i+width]);time.sleep(.0001)
   status,body,_,_=receive(s);assert (status,body)==(200,b'Hello, World!')
 rows.append({'fragmented_headers':[1,2,7,23],'status':'PASS'})
 for size in [0,1,4095,4096,8193,65537,1048576]:
  payload=bytes((i%251 for i in range(size)))
  with connect() as s:
   wire=request('/body',payload)
   for i in range(0,len(wire),1733):s.sendall(wire[i:i+1733])
   status,body,_,_=receive(s);assert (status,body)==(200,payload),(size,status,len(body))
 rows.append({'body_sizes':[0,1,4095,4096,8193,65537,1048576],'status':'PASS'})
 invalid=[b'GET / HTTP/1.1\r\n\r\n',b'GET / HTTP/1.1\r\nHost: \r\n\r\n',b'GET / HTTP/1.1\r\nHost: x\r\nHost: y\r\n\r\n',b'GET / HTTP/1.0\r\nHost: x\r\n\r\n',b'GET  / HTTP/1.1\r\nHost: x\r\n\r\n',b'GET /%xx HTTP/1.1\r\nHost: x\r\n\r\n',b'GET / HTTP/1.1\r\nHost : x\r\n\r\n',b'GET / HTTP/1.1\r\nHost: x\r\nBad: a\x00b\r\n\r\n',b'GET / HTTP/1.1\r\nHost: x\r\nTransfer-Encoding: chunked\r\n\r\n0\r\n\r\n',b'GET / HTTP/1.1\r\nHost: x\r\nContent-Length: 1\r\nContent-Length: 1\r\n\r\nx']
 for value in [b'-1',b'+1',b'1x',b'1, 1',b'',b'1048577',b'9999999999999999999']:invalid.append(b'POST /body HTTP/1.1\r\nHost: x\r\nContent-Length: '+value+b'\r\n\r\n')
 invalid.append(b'GET / HTTP/1.1\r\nHost: x\r\nX-Large: '+b'a'*17000+b'\r\n\r\n')
 for raw in invalid:
  with connect() as s:s.sendall(raw);assert receive(s)[0] in (400,413),raw[:100]
 rows.append({'invalid_requests':len(invalid),'status':'PASS'})
 with connect() as s:
  s.sendall(valid*90);pending=b''
  for _ in range(90):status,body,headers,pending=receive(s,pending);assert (status,body)==(200,b'Hello, World!')
  s.sendall(b'GET /headers HTTP/1.1\r\nHost: x\r\nX-Test: LAST\r\nConnection: upgrade, CLOSE\r\n\r\n');status,body,headers,pending=receive(s,pending);assert body==b'LAST' and headers[b'connection']==b'close';assert s.recv(1)==b''
 rows.append({'pipelined_requests':90,'comma_connection_close':'PASS'})
 with connect() as s:
  s.sendall(request('/body',b'first',close=False)+request('/body',b'second\x00body',close=False)+valid)
  pending=b''
  for expected in [b'first',b'second\x00body',b'Hello, World!']:
   status,body,headers,pending=receive(s,pending);assert status==200 and body==expected
 with connect() as s:
  s.sendall(b'POST /body HTTP/1.1\r\nHost: x\r\nContent-Length: 0000000000000000000001\r\nConnection: close\r\n\r\nx');assert receive(s)[1]==b'x'
 rows.append({'mixed_body_pipeline_and_leading_zero_length':'PASS'})
 with connect() as s:
  for i in range(100):s.sendall(valid);status,body,headers,_=receive(s);assert status==200;assert headers[b'connection']==(b'close' if i==99 else b'keep-alive')
  assert s.recv(1)==b''
 rows.append({'keepalive_cap':100,'status':'PASS'})
 def exercise(i):
  with connect() as s:
   payload=('payload-'+str(i)).encode();s.sendall(request('/handler/'+str(i),payload,b'X-Test: retained\r\n'));status,body,_,_=receive(s);assert status==200 and body==str(i).encode()+b':retained:'+payload
  with connect() as s:s.sendall(valid);s.shutdown(socket.SHUT_RDWR)
 with concurrent.futures.ThreadPoolExecutor(max_workers=8) as pool:list(pool.map(exercise,range(300)))
 rows.append({'concurrent_lifetimes_disconnects':300,'status':'PASS'})
 # Slow/partial peers may consume bounded slots, but shutdown must terminate.
 peers=[]
 for _ in range(4):s=connect();s.sendall(b'GET /plaintext HTTP/1.1\r\nHost:');peers.append(s)
 stopped=threading.Event()
 def drip():
  while not stopped.wait(.05):
   for peer in peers:
    try:peer.sendall(b'x')
    except OSError:pass
 feeder=threading.Thread(target=drip,daemon=True);feeder.start()
 started=time.monotonic();proc.send_signal(signal.SIGTERM)
 try:proc.wait(timeout=4)
 finally:stopped.set();feeder.join(timeout=1)
 for s in peers:s.close()
 assert proc.returncode==0;out,err=proc.communicate();assert not err,err
 rows.append({'slow_peer_shutdown_seconds':time.monotonic()-started,'status':'PASS'})
 a.out.parent.mkdir(parents=True,exist_ok=True);a.out.write_text(json.dumps({'status':'PASS','workers':a.workers,'tests':rows},indent=2));print('PASS',len(rows))
finally:
 if proc.poll() is None:proc.kill();proc.wait()
