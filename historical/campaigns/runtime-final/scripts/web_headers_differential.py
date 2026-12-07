#!/usr/bin/env python3
"""Seeded protocol/header representation oracle, including a real hash collision."""
import argparse,json,random,signal,socket,subprocess,time
from pathlib import Path
p=argparse.ArgumentParser();p.add_argument('server',type=Path);p.add_argument('--out',type=Path,required=True);a=p.parse_args();rng=random.Random(102427);names={};collision=None
for _ in range(250000):
 name=''.join(rng.choice('abcdefghijklmnopqrstuvwxyz0123456789-') for _ in range(10));h=5381
 for c in name:h=(h*33+ord(c))%4294967296
 if h in names and names[h]!=name:collision=(names[h],name);break
 names[h]=name
assert collision
with socket.socket() as s:s.bind(('127.0.0.1',0));port=s.getsockname()[1]
server=subprocess.Popen([a.server.resolve(),str(port)],stdout=subprocess.DEVNULL,stderr=subprocess.PIPE)
try:
 for _ in range(1000):
  assert server.poll() is None
  try:
   with socket.create_connection(('127.0.0.1',port),.1):pass
   break
  except OSError:time.sleep(.01)
 cases=0;fields=0
 for size in [1,5,10,20,40,100,400]:
  for rep in range(10):
   pairs=[('Host','localhost'),('Connection','close'),(collision[0],'collision-a'),(collision[1],'collision-b')];base=[]
   for i in range(size):
    name=rng.choice(base) if base and rng.randrange(4)==0 else 'x-'+''.join(rng.choice('abcdefghijklmnopqrstuvwxyz0123456789-') for _ in range(12));base.append(name)
    name=''.join(c.upper() if rng.randrange(2) else c for c in name);pairs.append((name,'v-'+str(i)+'-value'))
   expected={k.lower():v for k,v in pairs};wire=b'GET /inspect HTTP/1.1\r\n'+b''.join(k.encode()+b': \t'+v.encode()+b' \t\r\n' for k,v in pairs)+b'\r\n'
   assert len(wire)<16384
   with socket.create_connection(('127.0.0.1',port),10) as s:
    s.sendall(wire);data=b''
    while True:
     part=s.recv(65536)
     if not part:break
     data+=part
   head,body=data.split(b'\r\n\r\n',1);assert head.startswith(b'HTTP/1.1 200 ');assert json.loads(body)==expected,(size,rep);cases+=1;fields+=len(pairs)
 server.send_signal(signal.SIGTERM);_,err=server.communicate(timeout=10);assert server.returncode==0 and not err,err
 a.out.write_text(json.dumps(dict(status='PASS',requests=cases,header_fields=fields,seed=102427,collision=collision,coverage='Mixed case, duplicate last-value semantics, trimming, unique-key length/materialization, 1..400 headers and exact hash collision disambiguation'),indent=2));print('PASS',cases,fields,collision)
finally:
 if server.poll() is None:server.kill();server.wait()
