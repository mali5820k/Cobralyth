#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 Muhammad H. Ali
# SPDX-License-Identifier: MIT
"""Exercise actual staged releases via authenticated HTTPS using the selected installed SDK."""
import argparse
from contextlib import contextmanager, ExitStack
import hashlib
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path
import ssl
import subprocess
from tempfile import TemporaryDirectory
import threading
from urllib.parse import urlsplit


def h(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()


def check(condition, message):
    if not condition:
        raise ValueError(message)


@contextmanager
def https(cert, key, resources, log):
    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            payload = resources.get(self.path)
            status = 404 if payload is None else 302 if isinstance(payload, str) else 200
            log.append((self.path, status))
            self.send_response(status)
            if isinstance(payload, str):
                self.send_header("Location",payload)
            body = payload if isinstance(payload, bytes) else b""
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, *args):
            pass
    ctx=ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    ctx.minimum_version=ssl.TLSVersion.TLSv1_2
    ctx.load_cert_chain(cert,key)
    server=ThreadingHTTPServer(("127.0.0.1",0),Handler)
    server.socket=ctx.wrap_socket(server.socket,server_side=True)
    thread=threading.Thread(target=server.serve_forever,daemon=True)
    thread.start()
    try:
        yield "https://localhost:"+str(server.server_port)
    finally:
        server.shutdown()
        server.server_close()
        thread.join()


def qualify(stage, mirror, sdk, out, work, locked_app=False):
    cli=(sdk/"bin/clythp").resolve(strict=True)
    compiler=(sdk/"bin/clythc").resolve(strict=True)
    plan=json.loads((stage/"publication-plan.json").read_bytes())
    central=stage/"repositories"/plan["centralRepository"]
    index=json.loads((central/"clyth-repo-store.json").read_bytes())
    config=json.loads((central/"clythp.config.example.json").read_bytes())
    check(config["sources"]==[{"index":plan["indexUrl"]}],"published configuration URL differs from plan")
    home=work/"home"
    home.mkdir()
    cfg=home/".clythp.json"
    results=out/"locks"
    results.mkdir()
    ca=work/"ca.pem"
    server=work/"server.pem"
    key=work/"server.key"
    localenv={"HOME":str(home),"PATH":os.defpath,"LC_ALL":"C"}
    sdk_env={"HOME":str(home),"PATH":"","LC_ALL":"C","CLYTHP_CA_FILE":str(ca)}
    def openssl(*args):
        subprocess.run(["openssl",*args],cwd=work,env=localenv,check=True,capture_output=True)
    def call(exe,*args,env=None,want=0):
        completed=subprocess.run([exe,*args],cwd=work,env=sdk_env if env is None else env,
                                 capture_output=True,timeout=90)
        if (completed.returncode==0)!=(want==0):
            raise RuntimeError((str(exe),args,completed.returncode,completed.stderr.decode(errors="replace")))
        return completed.stdout.decode()
    openssl("req","-new","-x509","-newkey","rsa:2048","-nodes","-days","2","-subj","/CN=Clyth publication test CA",
            "-addext","basicConstraints=critical,CA:TRUE","-addext","keyUsage=critical,keyCertSign,cRLSign",
            "-keyout","ca.key","-out",str(ca))
    openssl("req","-new","-newkey","rsa:2048","-nodes","-subj","/CN=localhost","-keyout",str(key),"-out","server.csr")
    (work/"server.ext").write_text("subjectAltName=DNS:localhost\nbasicConstraints=critical,CA:FALSE\nextendedKeyUsage=serverAuth\nkeyUsage=digitalSignature\n")
    openssl("x509","-req","-in","server.csr","-CA",str(ca),"-CAkey","ca.key","-set_serial","7","-days","2",
            "-extfile","server.ext","-out",str(server))
    resources={}; metadata={}; index_log=[]; asset_log=[]
    public_rows={r["name"]+"@"+r["version"]:r for r in index["packages"]}
    expected=set(public_rows)
    checked=[]
    application={}
    def build_app():
        # Use the ordinary project lock and store, with no module or linker options.
        call(compiler,"build",work/"route.clyth","-o",work/"route",env=compiler_env)
        call(work/"route",env=compiler_env)
        return [h(work/"route"),h(work/"route.licenses.json")]
    with ExitStack() as stack:
        cdn=stack.enter_context(https(server,key,resources,asset_log))
        origin=stack.enter_context(https(server,key,metadata,index_log))
        idx_path=urlsplit(plan["indexUrl"]).path
        local_index=json.loads(json.dumps(index))
        for row in local_index["packages"]:
            for field in ("source","notices"):
                loc=urlsplit(row[field])
                dirname=loc.path.split("/")
                check(loc.scheme=="https" and loc.hostname=="github.com" and len(dirname)==7 and
                      dirname[1]==plan["owner"] and dirname[2]==row["repositoryName"] and
                      dirname[3:5]==["releases","download"] and dirname[5]=="v"+row["version"],"unexpected source release address")
                real=stage/"release-assets"/row["repositoryName"]/dirname[5]/dirname[6]
                check(h(real)==row[field+"Sha256"],"bad staged asset SHA-256")
                ephemeral="/objects/"+row[field+"Blake2b256"]+"?local-test=temporary"
                metadata[loc.path]=cdn+ephemeral
                resources[ephemeral]=real.read_bytes()
                row[field]=origin+loc.path
        metadata[idx_path]=json.dumps(local_index).encode()
        cfg.write_text(json.dumps({"schemaVersion":1,"sources":[{"index":origin+idx_path}]}))
        untrusted=dict(sdk_env,CLYTHP_CA_FILE=str(work/"missing-root.pem"))
        call(cli,"search",env=untrusted,want=1)
        # A trusted CA alone must not admit a mismatched service identity.
        call(cli,"--registry",origin.replace("localhost","127.0.0.1")+idx_path,"search",want=1)
        found=set(call(cli,"search").splitlines())
        check(found==expected,"online catalog identities differ: "+str(found^expected))
        for package in sorted(expected):
            row=public_rows[package];lock=results/(package+".lock")
            call(cli,"lock",package,"-o",lock)
            lines=lock.read_text().splitlines()
            portable=(mirror/row["portableLock"]).read_text().splitlines()[1:]
            check(lines[0]=="clythp-lock-v3" and ["\t".join(l.split("\t")[:4]) for l in lines[1:]]==portable,
                  "online and sealed dependency lock differ: "+package)
            check("local-test=temporary" not in lock.read_text(),"ephemeral redirect URL persisted in lock")
            dest=work/"online"/package
            call(cli,"sync",lock,"--dest",dest)
            current=dest/"current"
            check((current/"lock").read_bytes()==lock.read_bytes(),"installed lock differs")
            for line in lines[1:]:
                identity=line.split("\t")[0];release=public_rows[identity];installed=current/identity
                check(h(installed/"sources.zip")==release["sourceSha256"] and
                      h(installed/"sources.txt.licenses.json")==release["noticesSha256"],"installed bytes differ")
            checked.append({"package":package,"dependencies":len(portable)-1,"onlineLockSha256":h(lock)})
        primary=work/"online/web@0.1.0/current"
        compiler_env=dict(os.environ,HOME=str(home))
        for name in ("h2wire","web"):
            flags=["--module","h2wire="+str(work/"h2wire.cmod")] if name=="web" else []
            call(compiler,"build-module",primary/(name+"@0.1.0"),"--name",name,*flags,"-o",work/(name+".cmod"),env=compiler_env)
        if locked_app:
            (work/"clyth.lock").write_bytes((results/"web@0.1.0.lock").read_bytes())
            call(cli,"sync",work/"clyth.lock")
            (work/"route.clyth").write_text(
                'import web\nint32 main() { HttpRouter router = new HttpRouter(); '
                'router.add("GET","/item/:id",7); HttpRequest req = new HttpRequest(); '
                'req.method="GET"; req.setTarget("/item/42"); '
                'if(router.resolve(req)!=7 || req.parameter("id")!="42"){return 1;} return 0; }\n')
            application["onlineBuild"] = build_app()
        check(any(http==302 for _,http in index_log) and any(http==200 for _,http in asset_log),"release redirects were not followed")
        # Rejection must leave the previously installed dependency closure intact.
        digest="digest@0.1.0";row=public_rows[digest]
        path="/objects/"+row["sourceBlake2b256"]+"?local-test=temporary"
        resources[path]=b"manifest digest intentionally differs"
        call(cli,"sync",results/(digest+".lock"),"--dest",work/"invalid-install",want=1)
        check(not (work/"invalid-install/current").exists(),"invalid content was installed")
    for package in sorted(expected):
        call(cli,"--offline","--registry",mirror,"sync",results/(package+".lock"),"--dest",work/"offline"/package)
    if locked_app:
        application["originsStoppedRebuild"] = build_app()
        check(application["onlineBuild"]==application["originsStoppedRebuild"],
              "application or generated notices changed on offline rebuild")
    return {"schemaVersion":1,"provider":"installed SDK clythp","cliSha256":h(cli),
            "resolverSha256":h(sdk/"lib/clyth/clythp/libexec/clythp-core"),"compilerSha256":h(compiler),
            "registry":plan["indexUrl"],"qualification":"isolated authenticated localhost staging with a generated private test CA",
            "originValidation":"destination authority and raw-index authority rebased onto localhost; GitHub organization, release paths, version and content digests retained",
            "publicIndexTemplateSha256":h(central/"clyth-repo-store.json"),"checkedPackages":checked,"catalogPackages":len(expected),
            "indexFetches":sum(1 for p,s in index_log if p==idx_path and s==200),
            "validatedRedirectReads":sum(1 for p,s in asset_log if s==200),"offlineClosureCount":len(expected),
            "admissionChecks":["server identity mismatch rejected","missing trust anchor rejected","source digest mismatch rejected before installation"],
            "exampleModules":{n:h(work/(n+".cmod")) for n in ("h2wire","web")},
            "lockedApplicationAndNotices":application,"publicNetworkUsed":False}


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    for arg in ("stage","mirror","sdk","out"):p.add_argument("--"+arg,required=True,type=Path)
    p.add_argument("--locked-app",action="store_true",help="also build and execute an automatic-lock project using SDK packaging revision 6 or later")
    a=p.parse_args()
    out=a.out.resolve()
    out.mkdir(parents=True)
    with TemporaryDirectory(dir=out) as td:
        report=qualify(a.stage.resolve(),a.mirror.resolve(),a.sdk.resolve(),out,Path(td),a.locked_app)
    (out/"https-qualification.json").write_text(json.dumps(report,indent=2,sort_keys=True)+"\n")
    print(report["catalogPackages"],"real staged package releases installed with verified HTTPS and offline")
