#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2022 Muhammad H. Ali (mali5820k)
# SPDX-License-Identifier: MIT
"""Tiny HTTP/2 prior-knowledge correctness driver, not a throughput tool."""
import socket,struct

def frame(kind,flags,stream,payload=b''):
 return len(payload).to_bytes(3,'big')+bytes([kind,flags])+stream.to_bytes(4,'big')+payload

def headers(extra=0):
 b=b'\x82\x86\x84\x01\x09localhost'
 for i in range(extra):
  name=('x-test-'+str(i)).encode();value=b'value';b+=b'\x00'+bytes([len(name)])+name+bytes([len(value)])+value
 return b

class Client:
 def __init__(self,port):
  self.socket=socket.create_connection(('127.0.0.1',port),timeout=5);self.socket.settimeout(5);self.socket.setsockopt(socket.IPPROTO_TCP,socket.TCP_NODELAY,1);self.socket.sendall(b'PRI * HTTP/2.0\r\n\r\nSM\r\n\r\n'+frame(4,0,0));self.buffer=b'';self.next_stream=1;self.consumed=0
 def consume_data(self,length):
  # Completed response streams do not need more stream credit, but all DATA
  # consumes the persistent connection window (including any padding).
  self.consumed+=length
  if self.consumed>=32768:
   self.socket.sendall(frame(8,0,0,self.consumed.to_bytes(4,'big')));self.consumed=0
 def read(self,n):
  while len(self.buffer)<n:
   data=self.socket.recv(65536)
   if not data:raise RuntimeError('server closed before complete response')
   self.buffer+=data
  out=self.buffer[:n];self.buffer=self.buffer[n:];return out
 def request(self,extra=0):
  stream=self.next_stream;self.next_stream+=2;self.socket.sendall(frame(1,5,stream,headers(extra)));body=b''
  while True:
   h=self.read(9);n=int.from_bytes(h[:3],'big');kind=h[3];flags=h[4];sid=int.from_bytes(h[5:9],'big')&0x7fffffff;p=self.read(n)
   if kind==4 and not flags&1:self.socket.sendall(frame(4,1,0))
   if kind==6 and not flags&1:self.socket.sendall(frame(6,1,0,p))
   if kind==7:raise RuntimeError('GOAWAY '+p.hex())
   if sid!=stream:continue
   if kind==3:raise RuntimeError('RST_STREAM '+p.hex())
   if kind==0:self.consume_data(n);body+=p
   if kind in (0,1) and flags&1:
    assert body==b'Hello, World!',body;return body
 def close(self):self.socket.close()
