#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2022 Muhammad H. Ali (mali5820k)
# SPDX-License-Identifier: MIT
import argparse,concurrent.futures,http.client,json,os,signal,socket,subprocess,time,hashlib
from pathlib import Path
p=argparse.ArgumentParser();p.add_argument('server',type=Path);p.add_argument('--out',type=Path,required=True);p.add_argument('--requests',type=int,default=6000);p.add_argument('--expect-bounded',action='store_true');a=p.parse_args()
with socket.socket() as s:s.bind(('127.0.0.1',0));port=s.getsockname()[1]
server=subprocess.Popen([a.server.resolve(),str(port),'4'],stdout=subprocess.DEVNULL,stderr=subprocess.PIPE);rows=[];status='PASS';proc_path=None
def req(path='/plaintext'):
 c=http.client.HTTPConnection('127.0.0.1',port,timeout=8);c.request('GET',path,headers={'Connection':'close'});r=c.getresponse();b=r.read();assert r.status==200;c.close();return b
def snapshot(n):
 global proc_path
 if proc_path is None:
  for candidate in Path('/proc').iterdir():
   if not candidate.name.isdigit():continue
   try:
    command=(candidate/'cmdline').read_bytes().split(b'\0')
    if command[:2]==[str(a.server.resolve()).encode(),str(port).encode()]:proc_path=candidate;break
   except (OSError,PermissionError):pass
 metrics=list(map(int,req('/metrics').split(b',')));c,d=metrics[:2];rss=peak=0
 for line in ((proc_path/'status').read_text().splitlines() if proc_path else []):
  if line.startswith('VmRSS:'):rss=int(line.split()[1])
  if line.startswith('VmHWM:'):peak=int(line.split()[1])
 row={'requests':n,'created':c,'destroyed':d,'live_during_metrics':c-d,'rss_kib':rss,'peak_rss_kib':peak}
 if len(metrics)>2:row.update(zip(['live_estates','live_members','live_custody_slots','wrapped_live_allocations','wrapped_live_bytes'],metrics[2:]))
 rows.append(row)
try:
 deadline=time.monotonic()+10
 while True:
  assert server.poll() is None,'server exited'
  try:req();break
  except (ConnectionRefusedError,OSError):
   if time.monotonic()>deadline:raise
   time.sleep(.01)
 start=time.monotonic();snapshot(0)
 with concurrent.futures.ThreadPoolExecutor(max_workers=8) as pool:
  done=0
  while done<a.requests:
   count=min(500,a.requests-done);bodies=list(pool.map(lambda _:req(),range(count)));assert all(x==b'Hello, World!' for x in bodies);done+=count;time.sleep(.02);snapshot(done)
 elapsed=time.monotonic()-start
 bounded=all(x['live_during_metrics']<=5 for x in rows)
 if a.expect_bounded:assert bounded,rows[-1]
 server.send_signal(signal.SIGTERM);server.wait(timeout=8);assert server.returncode==0
except Exception as e:
 status='FAIL';error=str(e)
finally:
 if server.poll() is None:server.kill();server.wait()
 stderr=server.communicate()[1].decode(errors='replace')[-2000:]
 result={'status':status,'bounded_request_lifetimes':all(x['live_during_metrics']<=5 for x in rows),'samples':rows,'server_sha256':hashlib.sha256(a.server.read_bytes()).hexdigest(),'seconds':time.monotonic()-start if 'start' in locals() else None,'stderr':stderr,'error':locals().get('error'),'note':'Test-only atomic constructor/destructor counters; one current metrics request is expected live.'}
 a.out.parent.mkdir(parents=True,exist_ok=True);a.out.write_text(json.dumps(result,indent=2));print(json.dumps(result,indent=2))
raise SystemExit(status!='PASS')
