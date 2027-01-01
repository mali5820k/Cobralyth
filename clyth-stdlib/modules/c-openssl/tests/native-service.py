#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 Muhammad H. Ali
# SPDX-License-Identifier: MIT
"""Check OpenSSL 4.1.1 credentials, ALPN and both HTTP protocols on loopback."""
import argparse
import json
import os
from pathlib import Path
import socket
import subprocess
import tempfile
import time

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--server",type=Path,required=True)
    p.add_argument("--out",type=Path,required=True)
    args=p.parse_args()
    app=args.server.resolve(strict=True)
    args.out.mkdir(parents=True,exist_ok=True)
    rows=[]
    with tempfile.TemporaryDirectory(dir=args.out.resolve()) as scratch:
        where=Path(scratch)
        def run(*command,check=True):
            return subprocess.run(command,cwd=where,check=check,timeout=15,capture_output=True)
        def ssl(*args): return run("openssl",*args)
        ssl("req","-x509","-newkey","rsa:2048","-nodes","-subj","/CN=Fixture Root","-days","2",
            "-addext","basicConstraints=critical,CA:TRUE,pathlen:0","-addext","keyUsage=critical,keyCertSign,cRLSign",
            "-addext","subjectKeyIdentifier=hash","-keyout","root.key","-out","root.pem")
        ssl("req","-new","-newkey","rsa:2048","-nodes","-subj","/CN=Test Service","-keyout","leaf.key","-out","leaf.csr")
        (where/"leaf.ext").write_text("basicConstraints=critical,CA:FALSE\nkeyUsage=critical,digitalSignature\n"
                                      "extendedKeyUsage=serverAuth\nsubjectAltName=DNS:api.example.test\n"
                                      "subjectKeyIdentifier=hash\nauthorityKeyIdentifier=keyid:always\n")
        ssl("x509","-req","-in","leaf.csr","-sha256","-CA","root.pem","-CAkey","root.key","-set_serial","20",
            "-days","1","-extfile","leaf.ext","-out","leaf.pem")
        ssl("x509","-in","leaf.pem","-outform","DER","-out","leaf.der")
        for name in ("leaf","root"): ssl("rsa","-in",name+".key","-traditional","-outform","DER","-out",name+".key.der")
        for protocol in ("http/1.1","h2"):
            with socket.socket() as reserve:
                reserve.bind(("127.0.0.1",0));port=reserve.getsockname()[1]
            start=[app,"leaf.der",str(port),"api.example.test",protocol,""]
            bad=run(*start,"root.key.der",check=False)
            assert bad.returncode==3 and b"does not match" in bad.stdout,(bad.returncode,bad.stdout,bad.stderr)
            proc=subprocess.Popen([*start,"leaf.key.der"],cwd=where,stdout=subprocess.PIPE,stderr=subprocess.PIPE)
            try:
                for suite in ("TLS_AES_128_GCM_SHA256","TLS_CHACHA20_POLY1305_SHA256","TLS_AES_256_GCM_SHA384"):
                    command=["curl","--silent","--show-error","--noproxy","*","--connect-timeout","1","--max-time","5",
                             "--resolve",f"api.example.test:{port}:127.0.0.1","--cacert","root.pem",
                             "--tlsv1.3","--tls-max","1.3","--tls13-ciphers",suite,"--http1.1" if protocol=="http/1.1" else "--http2",
                             "-w","\n%{http_version} %{response_code}\n",f"https://api.example.test:{port}/hello/Ada"]
                    for _ in range(40):
                        result=run(*command,check=False)
                        if result.returncode!=7 or proc.poll() is not None: break
                        time.sleep(.05)
                    version="1.1" if protocol=="http/1.1" else "2"
                    assert result.returncode==0 and result.stdout==f"Hello Ada\n{version} 200\n".encode(), (protocol,suite,result.stdout,result.stderr)
                    rows.append({"protocol":protocol,"suite":suite,"status":200,"body":"Hello Ada"})
            finally:
                proc.terminate()
                try: stdout,stderr=proc.communicate(timeout=5)
                except subprocess.TimeoutExpired:
                    proc.kill();stdout,stderr=proc.communicate();raise
            assert proc.returncode==0,(proc.returncode,stdout,stderr)
    (args.out/"native-service.json").write_text(json.dumps(rows,indent=2)+"\n")
    print(f"{len(rows)} authenticated HTTP exchanges passed; mismatched RSA key rejected for both protocols")


if __name__=="__main__":
    main()
