#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2022 Muhammad H. Ali (mali5820k)
# SPDX-License-Identifier: MIT
"""Registry wire compatibility and authenticated read-only HTTP qualification."""
import argparse
from contextlib import contextmanager
import hashlib
import io
import json
import os
from pathlib import Path
import socketserver
import ssl
import subprocess
import tempfile
import threading
import zipfile

HEADER=b'clythp-index-v1\n'
def digest(data):
    return hashlib.blake2b(data,digest_size=32).hexdigest()


@contextmanager
def registry(responses,cert,key):
    class Handler(socketserver.StreamRequestHandler):
        def handle(self):
            line=self.rfile.readline(8192).decode('ascii')
            if not line: return
            method,path,protocol=line.split()
            assert (method,protocol)==('GET','HTTP/1.1')
            while self.rfile.readline(8192) not in (b'\r\n',b''):
                pass
            self.wfile.write(responses[path])
    class Server(socketserver.ThreadingTCPServer):
        daemon_threads=True
        allow_reuse_address=True
    ctx=ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    ctx.minimum_version=ssl.TLSVersion.TLSv1_2;ctx.load_cert_chain(cert,key)
    with Server(('127.0.0.1',0),Handler) as server:
        server.socket=ctx.wrap_socket(server.socket,server_side=True)
        thread=threading.Thread(target=server.serve_forever,daemon=True)
        thread.start()
        try:
            yield server.server_address[1]
        finally:
            server.shutdown();thread.join()


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('cli',type=Path)
    p.add_argument('--out',required=True,type=Path)
    p.add_argument('--local-only',action='store_true')
    args=p.parse_args();cli=args.cli.resolve();out=args.out.resolve();out.mkdir(exist_ok=True,parents=True)
    checks=[]
    with tempfile.TemporaryDirectory(dir=out) as scratch:
        work=Path(scratch);src=work/'source';src.mkdir()
        meta=dict(name='nativecase',version='1.0.0',dependencies=[],resources=['café.bin'],license='MIT',credits=['Example 😀'])
        license_text='MIT test fixture\nCopyright © contributors\n';filename='test.clyth'
        members={'package.json':json.dumps(meta).encode(),'sources.txt':(filename+'\n').encode(),
                 filename:b'int32 result() {return 42;}\n','café.bin':b'abc\x00\xff','LICENSE':license_text.encode()}
        packed=io.BytesIO()
        with zipfile.ZipFile(packed,'w',compression=zipfile.ZIP_STORED) as z:
            for name,data in members.items():
                (src/name).write_bytes(data);info=zipfile.ZipInfo(name);info.create_system=3;info.external_attr=0o100644<<16
                z.writestr(info,data)
        key='nativecase@1.0.0'
        record=dict(id=key,spdx='MIT',credits=meta['credits'],licenseFiles=[
            dict(path='LICENSE',text=license_text,sha256=hashlib.sha256(license_text.encode()).hexdigest())])
        notice=(json.dumps(dict(schemaVersion=1,components=[record]),sort_keys=True)+'\n').encode()
        idx=HEADER+f'{key}\t{digest(packed.getvalue())}\t{digest(notice)}\t-\n'.encode()
        local=work/'registry'
        env=dict(os.environ,PATH=str(work/'empty-path'))
        def run(reg,*cmd,ok=True,extra=None):
            result=subprocess.run([cli,'--registry',reg,*cmd],cwd=work,env=dict(env,**(extra or {})),capture_output=True,timeout=15)
            if (result.returncode==0)!=ok: raise RuntimeError(f'{cmd} {result.stderr!r}')
            return result
        run(local,'publish',src)
        assert (local/'index').read_bytes()==idx
        assert (local/'objects'/digest(notice)).read_bytes()==notice
        assert (local/'objects'/digest(packed.getvalue())).read_bytes()==packed.getvalue()
        checks.append('byte-identical v1 stored ZIP, UTF-8 filenames, ASCII-escaped Unicode notices and lock digests')
        run(local,'install',key,'--dest',work/'dest')
        assert (work/'dest/current'/key/'café.bin').read_bytes()==members['café.bin']
        checks.append('complete local publication and installation with empty executable search path')
        if args.local_only:
            assert b'local registries' in run('https://localhost:1','search',ok=False).stderr
            checks.append('local-only client rejects HTTPS explicitly')
        else:
            cert=work/'cert.pem';priv=work/'private.pem'
            subprocess.run(['openssl','req','-x509','-newkey','rsa:2048','-nodes','-days','1',
                '-subj','/CN=localhost','-addext','subjectAltName=DNS:localhost','-keyout',priv,'-out',cert],
                stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,check=True)
            responses={}
            def wire(headers,body=b'',status=b'200 OK'):
                return b'HTTP/1.1 '+status+b'\r\n'+headers+b'\r\n'+body
            chunked=b'%x\r\n'%len(idx)+idx+b'\r\n0\r\nX-Fixture: yes\r\n\r\n'
            responses['/good/index']=wire(b'Transfer-Encoding: chunked\r\n',chunked)
            responses['/redirect/index']=wire(b'Location: /good/index\r\n',status=b'302 Found')
            bad={'downgrade':wire(b'Location: http://localhost/good/index\r\n',status=b'302 Found'),
                 'partialstatus':wire(b'Content-Length: 0\r\n',status=b'206 Partial Content'),
                 'ambiguous':wire(b'Transfer-Encoding: chunked\r\nContent-Length: 0\r\n',chunked),
                 'limit':wire(b'Content-Length: 33554433\r\n'),
                 'short':wire(b'Content-Length: 90\r\n',b'bad'),
                 'duplicate':wire(b'Content-Length: 0\r\nContent-Length: 0\r\n'),
                 'encoding':wire(b'Content-Encoding: br\r\nContent-Length: 0\r\n'),
                 'misnamed':wire(b'Transfer-Encoding : compressed\r\nContent-Length: 0\r\n')}
            for name,raw in bad.items():responses['/'+name+'/index']=raw
            extra={'CLYTHP_CA_FILE':str(cert)}
            with registry(responses,cert,priv) as port:
                for name in ('good','redirect'):
                    assert run(f'https://localhost:{port}/{name}','search',extra=extra).stdout==(key+'\n').encode()
                for name in bad:run(f'https://localhost:{port}/{name}','search',extra=extra,ok=False)
                run(f'https://127.0.0.1:{port}/good','search',extra=extra,ok=False)
                run(f'https://localhost:{port}/good','search',extra={'CLYTHP_CA_FILE':str(work/'missing')},ok=False)
            checks.extend(['HTTPS chunk framing, trailers and authenticated same-origin redirect',
                           'peer identity mismatch and absent trusted CA rejected',
                           'framing/status/redirect rejections: '+', '.join(bad)])
    payload=dict(checks=checks,executableSha256=hashlib.sha256(cli.read_bytes()).hexdigest(),
                 coreSha256=hashlib.sha256((cli.parents[1]/'libexec/clythp-core').read_bytes()).hexdigest())
    (out/'native-client.json').write_text(json.dumps(payload,indent=2)+'\n')
if __name__=='__main__':main()
