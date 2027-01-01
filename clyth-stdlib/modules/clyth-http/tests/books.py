# SPDX-FileCopyrightText: 2026 Muhammad H. Ali
# SPDX-License-Identifier: MIT
"""Exercise the compiled example. Add --caddy PATH for verified HTTPS and WSS."""
import argparse, base64, hashlib, os, socket, ssl, subprocess, tempfile, time
from contextlib import contextmanager
from pathlib import Path

@contextmanager
def running(cmd, port, **opts):
    proc = subprocess.Popen(cmd, **opts)
    try:
        for _ in range(150):
            assert proc.poll() is None, cmd
            try:
                with socket.create_connection(('127.0.0.1', port), .1):
                    break
            except OSError:
                time.sleep(.02)
        else:
            raise TimeoutError(cmd)
        yield
    finally:
        proc.terminate()
        try:
            status = proc.wait(5)
        except subprocess.TimeoutExpired:
            proc.kill()
            proc.wait()
            raise
    assert status == 0, (cmd, status)

def rest(port, version, cert=None):
    url = f'https://localhost:{port}' if cert else f'http://127.0.0.1:{port}'
    mode = '--http1.1' if version == '1.1' else ('--http2' if cert else '--http2-prior-knowledge')
    cmd = ['curl','-q','--noproxy','*','-sS','--max-time','4',mode,'-i','-w','%{http_code} %{http_version}']
    if cert:
        for host, trust in [('localhost', []), ('127.0.0.1',['--cacert',cert])]:
            rejected=subprocess.run(cmd+trust+[f'https://{host}:{port}/health'],capture_output=True)
            assert rejected.returncode == 60, rejected.stderr
        cmd += ['--cacert', cert]
    def request(method, path, status, body=None, data=None, mime='application/json'):
        args = cmd+['-X',method,url+path]
        if data is not None:
            args += ['-H','Content-Type: '+mime,'--data-binary',data]
        raw = subprocess.check_output(args)
        assert raw.endswith(f'{status} {version}'.encode()), (args[:12],path,raw[:400])
        head, result = raw.rsplit(b'\r\n\r\n',1)
        if body is not None:
            assert result == f'{body}{status} {version}'.encode(), result[:200]
        if status == 201:
            assert b'location: /books/1' in head.lower(),head
        if status == 200:
            assert b'cache-control: no-store' in head.lower()
    request('GET','/health',200,'ok')
    for bad in ['{','{}','[]','{"title":false}','{"title":""}','{"x":4}']:
        request('POST','/books',400,None,bad)
    request('POST','/books',415,None,'bad','text/plain')
    request('POST','/books',413,None,'x'*4097)
    one, two = '{"title":"Dune"}','{"title":"Emma"}'
    request('POST','/books',201,one,one)
    request('GET','/books/1',200,one)
    request('PUT','/books/1',200,two,two)
    request('GET','/books/1',200,two)
    request('DELETE','/books/1',204,'')
    request('GET','/books/1',404)
    print(url, 'HTTP/'+version,'CRUD, headers, middleware and errors passed',flush=True)

def websocket(port, cert=None):
    def open_ws(origin='https://localhost:8443', expected=101):
        s = socket.create_connection(('127.0.0.1',port),3)
        if cert:
            s = ssl.create_default_context(cafile=cert).wrap_socket(s, server_hostname='localhost')
        key = base64.b64encode(os.urandom(16))
        s.sendall(b'GET /echo HTTP/1.1\r\nHost: localhost\r\nConnection: keep-alive, Upgrade\r\n'
                  b'Upgrade: websocket\r\nSec-WebSocket-Version: 13\r\nSec-WebSocket-Key: '+key+
                  b'\r\nOrigin: '+origin.encode()+b'\r\n\r\n')
        f=s.makefile('rb')
        head=f.readline()
        assert head.startswith(f'HTTP/1.1 {expected} '.encode()),head
        while True:
            line=f.readline()
            assert line
            if line==b'\r\n': break
            head+=line
        if expected==101:
            assert base64.b64encode(hashlib.sha1(key+b'258EAFA5-E914-47DA-95CA-C5AB0DC85B11').digest()) in head,head
        return s,f
    def frame(op,data):
        key=os.urandom(4)
        length=bytes([128+len(data)]) if len(data)<126 else b'\xfe'+len(data).to_bytes(2,'big')
        return bytes([op])+length+key+bytes(x^key[i%4] for i,x in enumerate(data))
    def receive(f,op,data):
        h=f.read(2)
        assert len(h)==2 and h[0]==op and h[1]<127, h
        n=h[1] if h[1]<126 else int.from_bytes(f.read(2),'big')
        actual=f.read(n)
        assert actual==data,(len(actual),actual[:40])
    s,f=open_ws('https://example.invalid',403)
    f.close()
    s.close()
    s,f=open_ws()
    with s,f:
        s.sendall(frame(1,b'a\xe2')+frame(137,b'ok')+frame(128,b'\x82\xac'))
        receive(f,138,b'ok')
        receive(f,129,b'a\xe2\x82\xac')
        for data in [b'',bytes(range(256)),b'x'*65535]:
            s.sendall(frame(130,data))
            receive(f,130,data)
        s.sendall(frame(136,b'\x03\xe8'))
        receive(f,136,b'\x03\xe8')
    for raw,code in [(b'\x81\x00',1002),(frame(129,b'\xff'),1007),(frame(136,b'x'),1002),
                     (frame(1,b'x'*40000)+frame(128,b'x'*30000),1009)]:
        s,f=open_ws()
        with s,f:
            s.sendall(raw)
            receive(f,136,code.to_bytes(2,'big'))
    print('WSS' if cert else 'WS','origin, handshake, fragmentation, ping, binary, close and errors passed',flush=True)

def multiplex(port):
    # HTTP/2 prior knowledge, two concurrent streams and a connection PING.
    def frame(kind, flags, stream, data):
        return len(data).to_bytes(3,'big')+bytes([kind,flags])+stream.to_bytes(4,'big')+data
    with socket.create_connection(('127.0.0.1',port),3) as sock, sock.makefile('rb') as reader:
        headers=b'\x82\x86\x01\x09localhost\x04\x07/health'
        sock.sendall(b'PRI * HTTP/2.0\r\n\r\nSM\r\n\r\n'+frame(4,0,0,b'')+frame(6,0,0,b'12345678')
                     +frame(1,5,1,headers)+frame(1,5,3,headers))
        ended=set()
        bodies={1:b'',3:b''}
        pong=False
        for _ in range(24):
            h=reader.read(9)
            assert len(h)==9
            data=reader.read(int.from_bytes(h[:3],'big'))
            kind,flags,stream=h[3],h[4],int.from_bytes(h[5:],'big')
            if kind==4 and not flags: sock.sendall(frame(4,1,0,b''))
            if kind==6 and flags==1 and data==b'12345678': pong=True
            if kind==0: bodies[stream]+=data
            if kind in (0,1) and flags&1: ended.add(stream)
            if len(ended)==2 and pong: break
        assert bodies=={1:b'ok',3:b'ok'} and pong
    print('H2 two streams and PING passed',flush=True)

def port():
    with socket.socket() as s:
        s.bind(('127.0.0.1',0))
        return s.getsockname()[1]

def main():
    p=argparse.ArgumentParser()
    p.add_argument('program',type=Path)
    p.add_argument('--caddy',type=Path)
    args=p.parse_args()
    for wire in (1,2):
        n=port()
        with running([args.program.resolve(),str(n),str(wire)],n):
            rest(n,'1.1' if wire==1 else '2')
            if wire==1: websocket(n)
            else: multiplex(n)
    if args.caddy:
        with tempfile.TemporaryDirectory(dir=Path.cwd()) as scratch:
            wd=Path(scratch)
            n=port()
            with running([args.program.resolve(),str(n),'1'],n):
                edge=port()
                config=(Path(__file__).resolve().parents[1]/'examples/web/Caddyfile').read_text()
                (wd/'Caddyfile').write_text(config.replace(':8080',':'+str(n)).replace(':8443',':'+str(edge)))
                subprocess.run(['openssl','req','-x509','-newkey','rsa:2048','-nodes','-keyout','localhost.key',
                    '-out','localhost.crt','-days','1','-subj','/CN=localhost','-addext','subjectAltName=DNS:localhost'],
                    cwd=wd,check=True,stderr=subprocess.DEVNULL)
                env=dict(os.environ,HOME=scratch,XDG_CONFIG_HOME=scratch,XDG_DATA_HOME=scratch)
                with running([args.caddy.resolve(),'run','--config','Caddyfile'],edge,cwd=wd,env=env):
                    rest(edge,'2',wd/'localhost.crt')
                    websocket(edge,wd/'localhost.crt')
                    assert subprocess.check_output(['curl','-q','--noproxy','*','--http1.1','--cacert',wd/'localhost.crt','-fsS',
                        f'https://localhost:{edge}/health'])==b'ok'
if __name__=='__main__':
    main()
