#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 Muhammad H. Ali
# SPDX-License-Identifier: MIT
"""Interleave two prebuilt senders. Count and hash every received plaintext byte."""
import hashlib, json, socket, ssl, statistics, subprocess, tempfile
from pathlib import Path

clients = {name: Path(name).resolve(strict=True) for name in ('direct','sender')}
expected = hashlib.sha256((b'A'+bytes(1022)+b'B')*(512+16384)).digest()
times = {name: [] for name in clients}
with tempfile.TemporaryDirectory(dir=Path.cwd()) as temp:
    root = Path(temp)
    def openssl(*args):
        subprocess.run(['openssl', *args], check=True, capture_output=True, cwd=root)
    openssl('req','-new','-x509','-newkey','rsa:2048','-nodes','-days','1','-subj','/CN=Fixture',
            '-keyout','root.key','-out','ca.pem','-addext','basicConstraints=critical,CA:TRUE')
    openssl('x509','-in','ca.pem','-outform','DER','-out','ca.der')
    openssl('req','-new','-newkey','rsa:2048','-nodes','-subj','/CN=Fixture Leaf','-keyout','key','-out','csr')
    (root/'extensions').write_text('subjectAltName=DNS:loop.example.test\nbasicConstraints=CA:FALSE\nextendedKeyUsage=serverAuth\n')
    openssl('x509','-req','-in','csr','-CA','ca.pem','-CAkey','root.key','-days','1','-set_serial','3',
            '-extfile','extensions','-out','leaf')
    ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    ctx.minimum_version=ctx.maximum_version=ssl.TLSVersion.TLSv1_3
    ctx.load_cert_chain(root/'leaf',root/'key')
    ctx.num_tickets=0
    ciphers=set()
    with socket.socket() as server:
        server.bind(('127.0.0.1',0))
        server.listen(1)
        server.settimeout(5)
        for trial in range(16):
            for name in list(clients)[::1 if trial%2==0 else -1]:
                with subprocess.Popen([clients[name],str(server.getsockname()[1])],cwd=root,stdout=subprocess.PIPE) as child:
                    with server.accept()[0] as raw:
                        raw.settimeout(10)
                        with ctx.wrap_socket(raw,server_side=True,suppress_ragged_eofs=False) as peer:
                            ciphers.add(peer.cipher()[0])
                            digest=hashlib.sha256()
                            while data:=peer.recv(65536):
                                digest.update(data)
                            assert digest.digest()==expected
                    out,_=child.communicate(timeout=5)
                    assert child.returncode==0,(name,child.returncode,out)
                    times[name].append(int(out)*1000/16384)
    assert len(ciphers)==1
    med={name:statistics.median(vals) for name,vals in times.items()}
    print(json.dumps(dict(suite=ciphers.pop(),writeBytes=1024,warmup=512,writes=16384,medianNs=med,
        deltaPercent=100*(med['sender']/med['direct']-1),samplesNs=times,verifiedSha256=expected.hex()),indent=2))
