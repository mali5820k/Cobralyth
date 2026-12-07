#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2022 Muhammad H. Ali (mali5820k)
# SPDX-License-Identifier: MIT
"""Exercise a read-only SDK's installed TLS modules, example and launchers on loopback."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
from pathlib import Path
import socket
import subprocess
import sys
import tempfile
import time

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/'packages/incubator/tlsserver/tests'))
from https import context, exchange, issue, native_reader


def exercise(prefix, at):
    tools=prefix/'lib/clyth/tlsserver'
    share=prefix/'share/clyth'
    modules=share/'modules'
    feed=at/'native-feed'
    subprocess.run(['bash',share/'packages/http/build-feed.sh',prefix/'bin/clythc',
                    modules,modules,feed],cwd=at,check=True)
    issue(at, intermediate=True)
    for ca in ('issuer','leaf'):
        subprocess.run(['openssl','x509','-in',at/(ca+'.pem'),'-outform','DER','-out',at/(ca+'.der')],check=True)
    checks=[]
    for protocol, workers in [('http/1.1',1),('h2',4)]:
        with socket.socket() as s:
            s.bind(('127.0.0.1',0))
            port=s.getsockname()[1]
        arguments=[tools/'tls-signer',at/'leaf.key',tools/'https-service',at/'leaf.der',
                   str(port),'api.example.test',protocol,at/'issuer.der']
        if workers==1:
            launch=['bash',tools/'run-signed.sh',*arguments]
        else:
            launch=['bash',tools/'run-workers.sh',prefix/'bin/http-workers',str(workers),*arguments]
        peer=context(at/'root.pem',[protocol])
        with subprocess.Popen(launch,cwd=at) as app:
            try:
                deadline=time.monotonic()+10
                while True:
                    try:
                        exchange(port,peer,protocol)
                        break
                    except ConnectionRefusedError:
                        if app.poll() is not None or time.monotonic()>deadline:
                            raise RuntimeError(f'installed service failed to start: {app.returncode}')
                        time.sleep(.025)
                if workers==1:
                    native_reader(feed,at,port)
                else:
                    seen=set()
                    with ThreadPoolExecutor(max_workers=workers) as pool:
                        while len(seen)<workers and time.monotonic()<deadline:
                            seen.update(int(value) for value in pool.map(
                                lambda _:exchange(port,peer,protocol,path='/worker',expected=None),range(workers)))
                    assert seen==set(range(workers)), seen
            finally:
                app.terminate()
                assert app.wait(timeout=8)==0
        checks.append(dict(alpn=protocol,workers=workers,client='native feed and OpenSSL' if workers==1 else 'OpenSSL'))
    return dict(checks=checks,detachedSdk=True,feedSha256=hashlib.sha256(feed.read_bytes()).hexdigest(),
                sdk=json.loads(subprocess.check_output([prefix/'bin/clythc','--metadata']))['release'])


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--prefix',type=Path,default=Path('/usr'))
    p.add_argument('--receipt',type=Path,required=True)
    a=p.parse_args()
    with tempfile.TemporaryDirectory(prefix='installed TLS test ') as name:
        result=exercise(a.prefix.resolve(),Path(name))
    a.receipt.write_text(json.dumps(result,indent=2)+'\n')
