#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 Muhammad H. Ali
# SPDX-License-Identifier: MIT
"""Run freshly built public applications against independent local peers."""
import argparse
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from datetime import datetime, timezone
import hashlib
import http.client
import json
import os
from pathlib import Path
import pty
import select
import signal
import socket
import ssl
import struct
import subprocess
import termios
import time
import tempfile

from gui_examples import canvas, counter, studio


def run(argv, **kw):
    return subprocess.run(argv,check=True,timeout=20,capture_output=True,**kw)


def free_port():
    with socket.socket() as s:
        s.bind(("127.0.0.1",0))
        return s.getsockname()[1]


@contextmanager
def server(argv):
    with subprocess.Popen(argv,stdout=subprocess.PIPE,stderr=subprocess.PIPE,start_new_session=True) as p:
        try:
            yield p
        finally:
            if p.poll() is None:os.killpg(p.pid,signal.SIGTERM)
            try:p.wait(2)
            except subprocess.TimeoutExpired:
                os.killpg(p.pid,signal.SIGKILL);p.wait(2)


def connect(port, proc):
    end=time.monotonic()+8
    while time.monotonic()<end:
        if proc.poll() is not None:
            raise RuntimeError(f"server exited {proc.returncode}: {proc.communicate()}")
        try:return socket.create_connection(("127.0.0.1",port),timeout=3)
        except ConnectionRefusedError:time.sleep(.015)
    raise TimeoutError("server did not open listener")


def http1(stream,path="/hello/Mira",headers=b""):
    stream.sendall(b"GET "+path.encode()+b" HTTP/1.1\r\nHost: api.example.test\r\n"+headers+b"Connection: close\r\n\r\n")
    response=http.client.HTTPResponse(stream)
    response.begin()
    return response.status,response.read()


def exact(stream,n):
    result=bytearray()
    while len(result)<n:
        block=stream.recv(n-len(result))
        if not block:raise EOFError("incomplete frame")
        result.extend(block)
    return bytes(result)


def h2frame(kind,flags,stream_id,payload):
    return len(payload).to_bytes(3,"big")+bytes([kind,flags])+stream_id.to_bytes(4,"big")+payload


def h2get(stream,secure=False):
    path=b"/hello/Mira";host=b"api.example.test"
    fields=bytes([0x82,0x87 if secure else 0x86,1,len(host)])+host+bytes([4,len(path)])+path
    stream.sendall(b"PRI * HTTP/2.0\r\n\r\nSM\r\n\r\n"+h2frame(4,0,0,b"")+h2frame(1,5,1,fields))
    body=b""; headers=False
    for _ in range(24):
        h=exact(stream,9);payload=exact(stream,int.from_bytes(h[:3],"big"));kind,flags=h[3],h[4];number=int.from_bytes(h[5:],"big")
        if kind==4 and not flags&1:stream.sendall(h2frame(4,1,0,b""))
        if kind==1 and number==1:headers=True
        if kind==0 and number==1:body+=payload
        if kind in (0,1) and flags&1 and number==1:
            assert headers and body==b"Hello Mira",body
            return body
    raise AssertionError("HTTP/2 stream did not complete")


def open_certificates(where):
    where.mkdir(exist_ok=True)
    config=where/"openssl.cnf"
    config.write_text("[req]\ndistinguished_name=dn\n[dn]\n")
    env=os.environ|{"OPENSSL_CONF":str(config)}
    def invoke(*args):run(["openssl",*args],cwd=where,env=env)
    invoke("req","-x509","-newkey","rsa:2048","-nodes","-sha256","-days","2","-subj","/CN=SDK Fixture Root",
        "-addext","basicConstraints=critical,CA:TRUE,pathlen:0","-addext","keyUsage=critical,keyCertSign,cRLSign",
        "-addext","subjectKeyIdentifier=hash","-keyout","root.key","-out","root.pem")
    invoke("req","-new","-newkey","rsa:2048","-nodes","-subj","/CN=fixture","-keyout","leaf.key","-out","leaf.csr")
    (where/"leaf.ext").write_text("basicConstraints=critical,CA:FALSE\nkeyUsage=critical,digitalSignature\nextendedKeyUsage=serverAuth\nsubjectAltName=DNS:api.example.test\nsubjectKeyIdentifier=hash\nauthorityKeyIdentifier=keyid:always\n")
    invoke("x509","-req","-in","leaf.csr","-sha256","-days","1","-CA","root.pem","-CAkey","root.key","-set_serial","15","-extfile","leaf.ext","-out","leaf.pem")
    for name in ("root","leaf"):invoke("x509","-in",name+".pem","-outform","DER","-out",name+".der")


def test_client(exe,ca):
    ctx=ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    ctx.minimum_version=ctx.maximum_version=ssl.TLSVersion.TLSv1_3;ctx.num_tickets=0
    ctx.load_cert_chain(ca/"leaf.pem",ca/"leaf.key")
    response=b"HTTP/1.1 200 OK\r\nContent-Length: 5\r\nConnection: close\r\n\r\nA\0BCD"
    def serve(sock,good):
        conn,_=sock.accept()
        with conn,ctx.wrap_socket(conn,server_side=True,do_handshake_on_connect=False) as tls:
            tls.settimeout(6)
            try:tls.do_handshake()
            except ssl.SSLError as alert:
                if not good and alert.reason=="SSLV3_ALERT_BAD_CERTIFICATE":return "bad_certificate"
                raise
            assert good and tls.version()=="TLSv1.3"
            request=b""
            while b"\r\n\r\n" not in request:
                b=tls.recv(4096)
                if not b:raise EOFError("unexpected close before headers")
                request+=b
            assert request==b"GET / HTTP/1.1\r\nHost: api.example.test\r\nConnection: close\r\n\r\n"
            tls.sendall(response[:30]);tls.sendall(response[30:]);tls.unwrap().close()
            return "TLSv1.3"
    with ThreadPoolExecutor(max_workers=1) as pool:
        for good in (True,False):
            with socket.socket() as s:
                s.bind(("127.0.0.1",0));s.listen(1);s.settimeout(8)
                peer=pool.submit(serve,s,good)
                identity="api.example.test" if good else "wrong.example.test"
                result=subprocess.run([exe,str(s.getsockname()[1]),ca/"root.der",identity,datetime.now(timezone.utc).strftime("%Y%m%d%H%M%SZ")],timeout=10,capture_output=True)
                assert (result.returncode==0)==good,(result.returncode,result.stdout,result.stderr)
                if good:assert result.stdout==response
                assert peer.result(timeout=8)==("TLSv1.3" if good else "bad_certificate")
    return "TLS 1.3, verified local trust root and DNS SAN, binary HTTP response; incorrect DNS rejected with authenticated bad_certificate"


def test_server(exe,ca,helper):
    for alpn in ("http/1.1","h2"):
        port=free_port()
        command=[helper,ca/"leaf.key",ca/"leaf.der",exe,ca/"leaf.der",str(port),"api.example.test",alpn]
        with server(command) as proc,connect(port,proc) as sock:
            ctx=ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
            ctx.minimum_version=ctx.maximum_version=ssl.TLSVersion.TLSv1_3;ctx.load_verify_locations(cafile=ca/"root.pem");ctx.set_alpn_protocols([alpn])
            with ctx.wrap_socket(sock,server_hostname="api.example.test") as tls:
                assert tls.version()=="TLSv1.3" and tls.selected_alpn_protocol()==alpn
                if alpn=="h2":h2get(tls,True)
                else:assert http1(tls)==(200,b"Hello Mira")
    return "TLS 1.3 with verified peer certificate, negotiated HTTP/1.1 and h2, exact routed bodies; service companion tls-signer uses OpenSSL"


def test_web(exe):
    for h1 in (True,False):
        port=free_port();args=[exe,*(["--http1"] if h1 else []),str(port),"127.0.0.1","7"]
        with server(args) as proc:
            with connect(port,proc) as stream:
                if h1:assert http1(stream)==(200,b"Hello Mira")
                else:h2get(stream)
            if h1:
                with connect(port,proc) as stream:assert http1(stream,headers=b"x-paused: yes\r\n")== (503,b"Temporarily paused")
    return "separate plaintext HTTP/1.1 and prior-knowledge HTTP/2 sessions, route parameter and middleware response"


def test_serial(exe,helper):
    master,slave=pty.openpty()
    try:
        original=termios.tcgetattr(slave)
        cmd=[helper,os.ttyname(slave),"115200","8N1","none","200","--",exe,"exchange"]
        with server(cmd) as proc:
            for i in range(2):
                received=b""
                while len(received)<4:
                    if not select.select([master],[],[],5)[0]:raise TimeoutError("serial packet")
                    received+=os.read(master,4-len(received))
                assert received==b"A\0\xff"+bytes([i])
                os.write(master,received[:2]);time.sleep(.01);os.write(master,received[2:])
            assert proc.wait(5)==0,proc.stderr.read()
        assert termios.tcgetattr(slave)==original
        return "Linux PTY binary roundtrip including 0x00/0xff, fragmented reads, timeout, invalid span, explicit close, original termios restored"
    finally:os.close(master);os.close(slave)


def check_record(project):
    exe=project/"application";report=json.loads((project.parent/"build-results.json").read_bytes())[project.name]
    assert hashlib.sha256(exe.read_bytes()).hexdigest()==report["executableSha256"]
    return exe


def exercise(work,companion,ca,selected):
    work=work.resolve();
    if not selected or {"https-get","https-serve"}.intersection(selected):open_certificates(ca)
    tasks={
        "h2frame":lambda e:(run([e]),"HTTP/2 SETTINGS frame and truncated input")[1],
        "web":test_web,
        "gui":studio,
        "graphics":counter,
        "canvas":canvas,
        "aes":lambda e:(run([e]),"NIST zero-key/empty-message GCM tag, decrypt, altered-tag rejection")[1],
        "https-get":lambda e:test_client(e,ca),
        "https-serve":lambda e:test_server(e,ca,companion/"bin/tls-signer"),
        "serial":lambda e:test_serial(e,companion/"bin/serial-session"),
    }
    receipt=work/"runtime-results.json"
    report=json.loads(receipt.read_bytes()) if selected and receipt.exists() else {}
    if selected and not set(selected).issubset(tasks):raise ValueError("unknown fixture")
    for name,task in tasks.items():
        if selected and name not in selected:continue
        try:report[name]={"passed":task(check_record(work/name))}
        except Exception as er:report[name]={"failed":repr(er)}
        receipt.write_text(json.dumps(report,indent=2)+"\n");print(name,report[name],flush=True)
    return all("passed" in result for result in report.values())


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--work",type=Path,required=True)
    parser.add_argument("--companion",type=Path,required=True)
    parser.add_argument("--only",nargs="+",help="Rerun named fixtures and retain the other observations")
    args=parser.parse_args()
    with tempfile.TemporaryDirectory(dir=args.work) as ca:
        passed=exercise(args.work,args.companion,Path(ca),args.only)
    raise SystemExit(0 if passed else 1)
