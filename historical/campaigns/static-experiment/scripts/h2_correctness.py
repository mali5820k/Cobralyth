#!/usr/bin/env python3
import argparse,socket,subprocess,time
from pathlib import Path
from h2_client import Client,frame,headers
p=argparse.ArgumentParser();p.add_argument('--server',type=Path,required=True);p.add_argument('--log',type=Path,required=True);a=p.parse_args();s=socket.socket();s.bind(('127.0.0.1',0));port=s.getsockname()[1];s.close()
with a.log.open('w') as log:
 proc=subprocess.Popen([str(a.server.resolve()),str(port)],stdout=log,stderr=subprocess.STDOUT)
 try:
  for _ in range(200):
   if proc.poll()!=None:raise RuntimeError(a.log.read_text())
   try:c=Client(port);break
   except OSError:time.sleep(.01)
  else:raise RuntimeError('not ready')
  for n in (0,0,20,40,0):c.request(n)
  c.close();c=Client(port)
  # Stream 1 retains a dynamic-table text entry. Stream 3 evicts it before
  # stream 1 completes, exercising real overlapping aliases and fallback.
  c.socket.sendall(frame(1,4,1,headers()+b'\x40\x08x-shared\x08retained'))
  c.socket.sendall(frame(1,5,3,b'\x20'+headers()))
  c.socket.sendall(frame(0,1,1))
  bodies={1:b'',3:b''};done=set()
  while len(done)!=2:
   h=c.read(9);n=int.from_bytes(h[:3],'big');kind=h[3];flags=h[4];sid=int.from_bytes(h[5:9],'big')&0x7fffffff;data=c.read(n)
   if kind==4 and not flags&1:c.socket.sendall(frame(4,1,0))
   if kind==7:raise RuntimeError('GOAWAY '+data.hex())
   if kind==3:raise RuntimeError('RST '+data.hex())
   if sid in bodies:
    if kind==0:bodies[sid]+=data
    if kind in (0,1) and flags&1:done.add(sid)
  assert all(v==b'Hello, World!' for v in bodies.values()),bodies;c.close();proc.terminate();rc=proc.wait(timeout=10);assert rc==0,(rc,a.log.read_text())
 finally:
  if proc.poll() is None:proc.kill();proc.wait()
print('HTTP/2 headers, pending dynamic-entry eviction and close PASS')
