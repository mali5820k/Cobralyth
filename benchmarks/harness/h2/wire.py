# SPDX-FileCopyrightText: 2022 Muhammad H. Ali (mali5820k)
# SPDX-License-Identifier: MIT
"""Shared wire checks for the matched HTTP/2 workload."""
import time,json,re
from h2_client import Client,frame,headers

def fresh_client(proc,port,log):
 for _ in range(300):
  if proc.poll() is not None:raise AssertionError('server exited before ready: '+log.read_text())
  try:return Client(port)
  except OSError:time.sleep(.01)
 raise AssertionError('server did not become ready')

def eviction(c):
 # Hold stream1's decoded dynamic-table values while stream3 evicts the table.
 c.socket.sendall(frame(1,4,1,headers()+b'\x40\x08x-shared\x08retained'))
 c.socket.sendall(frame(1,5,3,b'\x20'+headers()));c.socket.sendall(frame(0,1,1))
 bodies={1:b'',3:b''};done=set()
 while len(done)!=2:
  h=c.read(9);n=int.from_bytes(h[:3],'big');kind=h[3];flags=h[4];sid=int.from_bytes(h[5:9],'big')&0x7fffffff;data=c.read(n)
  if kind==4 and not flags&1:c.socket.sendall(frame(4,1,0))
  if kind in (3,7):raise AssertionError('HTTP/2 error '+data.hex())
  if sid in bodies:
   if kind==0:bodies[sid]+=data
   if kind in (0,1) and flags&1:done.add(sid)
 assert all(v==b'Hello, World!' for v in bodies.values()),bodies

def pipelined(c,count):
 streams=list(range(1,count*2,2));c.socket.sendall(b''.join(frame(1,5,i,headers(i%3)) for i in streams));bodies={i:b'' for i in streams};done=set()
 while len(done)!=len(streams):
  h=c.read(9);n=int.from_bytes(h[:3],'big');kind=h[3];flags=h[4];sid=int.from_bytes(h[5:9],'big')&0x7fffffff;data=c.read(n)
  if kind==4 and not flags&1:c.socket.sendall(frame(4,1,0))
  if kind in (3,7):raise AssertionError('HTTP/2 error '+data.hex())
  if sid in bodies:
   if kind==0:bodies[sid]+=data
   if kind in (0,1) and flags&1:done.add(sid)
 assert all(v==b'Hello, World!' for v in bodies.values()),bodies

def audit(text):
 matches=re.findall(r'OG_AUDIT (\{[^\n]+\})',text)
 assert matches,'missing OG runtime teardown audit'
 data=json.loads(matches[-1])
 assert all(data.get(k,0)==0 for k in ['liveEntities','liveRegions','dynamicGuards']),data
 return data

