# SPDX-FileCopyrightText: 2026 Muhammad H. Ali
# SPDX-License-Identifier: MIT
"""Run the resource client against a disposable, loopback-only HTTPS server."""
from pathlib import Path
from http.server import HTTPServer, BaseHTTPRequestHandler
import json, ssl, subprocess, sys, tempfile, threading

collection = '/api/v1/namespaces/demo/configmaps'
listing = '/apis/apps/v1/namespaces/demo/deployments?limit=1&'
item = collection+'/colors'
expected = [('GET',listing+'labelSelector=app%3Dweb'),('GET',listing+'continue=a%2B%2F%3D&labelSelector=app%3Dweb'),
            ('POST',collection),('GET',item),('PUT',item),('PATCH',item),('DELETE',item),('GET',item)]
seen=[]
class Fixture(BaseHTTPRequestHandler):
    protocol_version='HTTP/1.1'
    def handle_request(self):
        i=len(seen)
        assert expected[i]==(self.command,self.path), (i,self.command,self.path)
        assert self.headers['Authorization']=='Bearer fixture-token'
        raw=self.rfile.read(int(self.headers.get('Content-Length',0)))
        obj=json.loads(raw) if raw else None
        code=200
        if i<2:
            result=dict(apiVersion='apps/v1',kind='DeploymentList',
                        metadata={'resourceVersion':'53','continue':'' if i else 'a+/='},
                        items=[dict(metadata=dict(name='second' if i else 'demo',namespace='demo'))])
        elif i<6:
            if i==2:
                assert obj==dict(apiVersion='v1',kind='ConfigMap',metadata=dict(name='colors'),data=dict(color='blue'))
                code=201
            if i==4:
                assert obj==self.server.current
            if i==5:
                assert self.headers.get_content_type()=='application/merge-patch+json'
                assert obj=={'data':{'color':'green'}}
            result=dict(apiVersion='v1',kind='ConfigMap',metadata=dict(name='colors',namespace='demo',resourceVersion=str(max(1,i-2))),
                        data=dict(color='green' if i==5 else 'blue'))
            self.server.current=result
        else:
            if i==7: code=404
            result=dict(apiVersion='v1',kind='Status',status='Failure' if code==404 else 'Success',code=code)
        seen.append((self.command,self.path))
        body=json.dumps(result,separators=(',',':')).encode()
        self.send_response(code)
        self.send_header('Connection','close')
        self.send_header('Content-Type','application/json')
        self.send_header('Content-Length',str(len(body)))
        self.end_headers()
        self.wfile.write(body)
    do_GET=do_POST=do_PATCH=do_PUT=do_DELETE=handle_request

def run(client):
    with tempfile.TemporaryDirectory() as temp:
        d=Path(temp)
        def openssl(*args):
            subprocess.run(["openssl", *args], check=True, cwd=d,
                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        openssl("req","-x509","-newkey","rsa:2048","-nodes","-days","2","-sha256","-subj","/CN=Clyth ephemeral test CA",
                "-addext","basicConstraints=critical,CA:TRUE,pathlen:0","-addext","keyUsage=critical,keyCertSign,cRLSign",
                "-keyout","ca.key","-out","ca.pem")
        openssl("req","-new","-newkey","rsa:2048","-nodes","-subj","/CN=api.clyth.test","-keyout","api.key","-out","api.csr")
        (d/"server.ext").write_text("basicConstraints=critical,CA:FALSE\nkeyUsage=critical,digitalSignature\nextendedKeyUsage=serverAuth\nsubjectAltName=DNS:api.clyth.test,IP:127.0.0.1\nsubjectKeyIdentifier=hash\nauthorityKeyIdentifier=keyid:always\n")
        openssl("x509","-req","-in","api.csr","-sha256","-days","1","-CA","ca.pem","-CAkey","ca.key","-set_serial","17","-extfile","server.ext","-out","api.pem")
        openssl("x509","-in","ca.pem","-outform","DER","-out","ca.der")
        ctx=ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        ctx.minimum_version=ctx.maximum_version=ssl.TLSVersion.TLSv1_3
        ctx.set_ecdh_curve('X25519')
        ctx.load_cert_chain(d/'api.pem',d/'api.key')
        with HTTPServer(('127.0.0.1',0),Fixture) as server:
            server.socket=ctx.wrap_socket(server.socket,server_side=True)
            worker=threading.Thread(target=server.serve_forever,daemon=True)
            worker.start()
            try:
                (d/'input').write_bytes(b'fixture-token\n')
                with (d/'input').open('rb') as inp:
                    subprocess.run([client,'api.clyth.test',str(server.server_port),d/'ca.der','demo','127.0.0.1'],
                                   stdin=inp,check=True,timeout=30)
                assert seen==expected, seen
            finally:
                server.shutdown()
                worker.join()
if __name__=='__main__':
    run(Path(sys.argv[1]).resolve())
