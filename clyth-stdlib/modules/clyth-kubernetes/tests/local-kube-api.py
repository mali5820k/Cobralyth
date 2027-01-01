#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 Muhammad H. Ali
# SPDX-License-Identifier: MIT
"""Exercise the native client against a disposable Kubernetes control plane in an offline container."""
import argparse
from contextlib import contextmanager
import hashlib
import json
import os
from pathlib import Path
import secrets
import ssl
import socket
import subprocess
import tempfile
import time
import urllib.error
import urllib.request


@contextmanager
def service(command, folder, log):
    with log.open("w") as stream:
        proc = subprocess.Popen(command, cwd=folder, stdout=stream, stderr=subprocess.STDOUT)
        try:
            yield proc
        finally:
            if proc.poll() is None:
                proc.terminate()
                try:
                    proc.wait(timeout=10)
                except subprocess.TimeoutExpired:
                    proc.kill(); proc.wait()


def qualify(client, kube, etcd, out, request_client_certificate=False, certificate_client=None, client_intermediate=False):
    # No kubeconfig, cluster address or existing credentials are accepted.
    if {name for _,name in socket.if_nameindex()} != {"lo"}:
        raise RuntimeError("run this fixture in a disposable container with --network=none")
    os.umask(0o077)
    out.mkdir(exist_ok=True, parents=True)
    proof = {"api": subprocess.check_output([kube, "--version"], text=True).strip(),
             "etcd": subprocess.check_output([etcd, "--version"], text=True).splitlines()[0],
             "clientSha256": hashlib.sha256(client.read_bytes()).hexdigest(),
             "namespace": "default", "nodes": 0}
    with tempfile.TemporaryDirectory(dir=out) as temp:
        d = Path(temp)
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
        openssl("genpkey","-algorithm","RSA","-pkeyopt","rsa_keygen_bits:2048","-out","service.key")
        read, setup = secrets.token_hex(32), secrets.token_hex(32)
        (d/"users.csv").write_text(f"{read},clyth-reader,1001\n{setup},clyth-fixture,1002\n")
        policy = [{"user":"clyth-fixture","readonly":False,"apiGroup":"","resource":"configmaps","namespace":"default"}]
        if certificate_client is not None:
            request_client_certificate = True
            openssl("req","-x509","-newkey","rsa:2048","-nodes","-days","2","-sha256","-subj","/CN=Clyth client test CA",
                    "-addext","basicConstraints=critical,CA:TRUE,pathlen:"+("1" if client_intermediate else "0"),"-addext","keyUsage=critical,keyCertSign,cRLSign",
                    "-keyout","client-ca.key","-out","client-ca.pem")
            issuing_ca = "client-ca"
            if client_intermediate:
                issuing_ca = "client-intermediate"
                openssl("req","-new","-newkey","rsa:2048","-nodes","-subj","/CN=Clyth client issuing CA",
                        "-keyout",issuing_ca+".key","-out",issuing_ca+".csr")
                (d/"intermediate.ext").write_text("basicConstraints=critical,CA:TRUE,pathlen:0\nkeyUsage=critical,keyCertSign,cRLSign\n"
                                                  "subjectKeyIdentifier=hash\nauthorityKeyIdentifier=keyid:always\n")
                openssl("x509","-req","-in",issuing_ca+".csr","-sha256","-days","1","-CA","client-ca.pem","-CAkey","client-ca.key",
                        "-set_serial","18","-extfile","intermediate.ext","-out",issuing_ca+".pem")
                openssl("x509","-in",issuing_ca+".pem","-outform","DER","-out",issuing_ca+".der")
            openssl("req","-new","-newkey","rsa:2048","-nodes","-subj","/CN=clyth-cert-reader",
                    "-keyout","reader.key","-out","reader.csr")
            (d/"client.ext").write_text("basicConstraints=critical,CA:FALSE\nkeyUsage=critical,digitalSignature\n"
                                        "extendedKeyUsage=clientAuth\nsubjectKeyIdentifier=hash\nauthorityKeyIdentifier=keyid:always\n")
            openssl("x509","-req","-in","reader.csr","-sha256","-days","1","-CA",issuing_ca+".pem","-CAkey",issuing_ca+".key",
                    "-set_serial","19","-extfile","client.ext","-out","reader.pem")
            openssl("x509","-in","reader.pem","-outform","DER","-out","reader.der")
            openssl("rsa","-in","reader.key","-traditional","-outform","DER","-out","reader.key.der")
            # This distinct identity has no token in users.csv.
            policy.append({"user":"clyth-cert-reader","readonly":True,"apiGroup":"","resource":"pods","namespace":"default"})
        for user, readonly in [("clyth-reader",True),("clyth-fixture",False)]:
            policy.append({"user":user,"readonly":readonly,"apiGroup":"","resource":"pods","namespace":"default"})
        policy.append({"user":"clyth-fixture","readonly":False,"apiGroup":"apps","resource":"deployments","namespace":"default"})
        policy.append({"user":"clyth-fixture","readonly":True,"nonResourcePath":"/readyz"})
        (d/"policy.jsonl").write_text("".join(json.dumps({"apiVersion":"abac.authorization.kubernetes.io/v1beta1","kind":"Policy","spec":x})+"\n" for x in policy))
        ctx=ssl.create_default_context(cafile=str(d/"ca.pem"))
        base="https://127.0.0.1:7443"
        def api(path, data=None, key=setup):
            # Independent fixture provisioning and result oracle. Only the
            # isolated etcd instance can receive resources, and it has no kubelet.
            req=urllib.request.Request(base+path,data=None if data is None else json.dumps(data).encode(),
                                       headers={"Authorization":"Bearer "+key,"Content-Type":"application/json","Accept":"application/json"})
            with urllib.request.urlopen(req,context=ctx,timeout=5) as reply: return reply.read()
        def create(name):
            api("/api/v1/namespaces/default/pods",
                {"apiVersion":"v1","kind":"Pod","metadata":{"name":name},
                 "spec":{"containers":[{"name":"sample","image":"example.invalid/fixture:local"}]}})
        command=[kube,"--bind-address=127.0.0.1","--advertise-address=127.0.0.1","--secure-port=7443",
                 "--etcd-servers=http://127.0.0.1:2379","--service-cluster-ip-range=10.88.0.0/24",
                 "--service-account-issuer=https://api.clyth.test","--service-account-key-file=service.key",
                 "--service-account-signing-key-file=service.key","--tls-cert-file=api.pem","--tls-private-key-file=api.key",
                 "--cert-dir="+str(d),"--token-auth-file=users.csv","--authorization-mode=ABAC",
                 "--authorization-policy-file=policy.jsonl","--anonymous-auth=false","--disable-admission-plugins=ServiceAccount"]
        if request_client_certificate:
            command.append("--client-ca-file=" + ("client-ca.pem" if certificate_client is not None else "ca.pem"))
        proof["optionalClientCertificateRequest"] = request_client_certificate
        with service([etcd,"--data-dir="+str(d/"etcd"),"--log-level=error"],d,out/"etcd.log"), service(command,d,out/"apiserver.log") as server:
            deadline=time.monotonic()+45
            while time.monotonic()<deadline:
                if server.poll() is not None:raise RuntimeError("kube-apiserver stopped; inspect apiserver.log")
                try:
                    if api("/readyz")==b"ok":break
                except (OSError,urllib.error.URLError):time.sleep(.12)
            else:raise RuntimeError("API did not become ready")
            handshake=subprocess.run(["openssl","s_client","-connect","127.0.0.1:7443","-servername","api.clyth.test",
                                      "-tls1_3","-CAfile",str(d/"ca.pem"),"-verify_hostname","api.clyth.test","-verify_return_error","-msg"],
                                     input=b"",capture_output=True,timeout=5,check=True)
            headers=[line for line in handshake.stdout.decode(errors="replace").splitlines() if line.startswith((">>>","<<<")) and "Handshake" in line]
            assert any("CertificateRequest" in line for line in headers)==request_client_certificate,headers
            (out/"handshake.txt").write_text("\n".join(headers)+"\n")
            names=[f"range-{i:02d}" for i in range(51)]
            for name in names:create(name)
            args=[client,"api.clyth.test","7443",d/"ca.der","default","127.0.0.1"]
            result=subprocess.run(args,input=(read+"\n").encode(),capture_output=True,timeout=30)
            assert result.returncode==0 and result.stdout.decode().splitlines()==names,(result.returncode,result.stdout[:180],result.stderr[:180])
            selected={"app":"demo"}
            api("/apis/apps/v1/namespaces/default/deployments",
                {"apiVersion":"apps/v1","kind":"Deployment","metadata":{"name":"demo","labels":selected},
                 "spec":{"replicas":0,"selector":{"matchLabels":selected},"template":{"metadata":{"labels":selected},
                         "spec":{"containers":[{"name":"fixture","image":"example.invalid/fixture:local"}]}}}})
            for selector,expected in [("app=demo",["demo"]),("app=other",[])]:
                result=subprocess.run([client.with_name("resources"),*args[1:],"deployments",selector],
                                      input=setup.encode(),capture_output=True,timeout=30)
                assert result.returncode==0 and result.stdout.decode().splitlines()==expected, result.stdout[:200]
            proof["deployments"]=["label hit","label miss"]
            write_args=[client.with_name("configmap"), *args[1:]]
            denied_write=subprocess.run(write_args,input=read.encode(),capture_output=True,timeout=12)
            assert denied_write.returncode!=0 and b"403" in denied_write.stdout,denied_write.stdout[:160]
            result=subprocess.run(write_args,input=setup.encode(),capture_output=True,timeout=30)
            assert result.returncode==0,(result.stdout[-250:],result.stderr[:120])
            data=result.stdout.decode().strip()
            decoder=json.JSONDecoder()
            for color in ["blue","green","green","green"]:
                obj,at=decoder.raw_decode(data)
                assert obj["data"]["color"]==color and obj["metadata"]["name"]=="clyth-example"
                data=data[at:].strip()
            assert json.loads(data).get("kind") in ("ConfigMap","Status")
            try:
                api("/api/v1/namespaces/default/configmaps/clyth-example")
                raise AssertionError("config map still present")
            except urllib.error.HTTPError as missing:
                assert missing.code==404
            proof["configMap"]=["403 control","POST","PATCH","GET","PUT","DELETE","404 independent check"]
            proof["nativeListed"]=len(names);proof["nativePageSize"]=50
            other=list(args);other[4]="kube-system"
            denied=subprocess.run(other,input=read.encode(),capture_output=True,timeout=10)
            assert denied.returncode!=0 and b"403" in denied.stdout+denied.stderr,(denied.returncode,denied.stdout)
            proof["otherNamespace"]="403"
            if certificate_client is not None:
                try:
                    with urllib.request.urlopen(base+"/api/v1/namespaces/default/pods",context=ctx,timeout=5):
                        raise AssertionError("expected unauthenticated request to be rejected")
                except urllib.error.HTTPError as error:
                    assert error.code == 401, error.code
                cert_args=[certificate_client,*args[1:],d/"reader.der",d/"reader.key.der"]
                if client_intermediate:
                    missing=subprocess.run(cert_args,stdin=subprocess.DEVNULL,capture_output=True,timeout=10)
                    assert missing.returncode!=0 and not any(n.encode() in missing.stdout for n in names)
                    cert_args.append(d/"client-intermediate.der")
                listed=subprocess.run(cert_args,stdin=subprocess.DEVNULL,capture_output=True,timeout=30)
                assert listed.returncode==0 and listed.stdout.decode().splitlines()==names,(listed.returncode,listed.stdout[:260])
                cert_args[4]="kube-system"
                rejected=subprocess.run(cert_args,stdin=subprocess.DEVNULL,capture_output=True,timeout=10)
                assert rejected.returncode!=0 and b"403" in rejected.stdout+rejected.stderr,(rejected.returncode,rejected.stdout[:260])
                proof["clientCertificate"]={
                    "clientSha256":hashlib.sha256(certificate_client.read_bytes()).hexdigest(),
                    "subjectCN":"clyth-cert-reader", "configuredBearerToken":False, "withoutCredentials":401,
                    "nativeListed":len(names), "pageSize":50, "otherNamespace":403,
                    "clientIntermediate":client_intermediate, "missingIntermediateRejected":True if client_intermediate else None,
                }
            rv=json.loads(api("/api/v1/namespaces/default/pods?limit=1",key=read))["metadata"]["resourceVersion"]
            with subprocess.Popen([*args,rv],stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.PIPE) as watch:
                try:
                    create("watched")
                    stdout,stderr=watch.communicate(read.encode(),timeout=15)
                    assert watch.returncode==0 and stdout.decode().strip().startswith("ADDED watched "),(watch.returncode,stdout[:240],stderr[:240])
                    proof["nativeWatch"]=stdout.decode().strip()
                finally:
                    if watch.poll() is None:watch.kill();watch.wait()
    (out/"receipt.json").write_text(json.dumps(proof,indent=2)+"\n")
    print(json.dumps(proof),flush=True)


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    for name in ("client","apiserver","etcd","out"): p.add_argument("--"+name,type=Path,required=True)
    p.add_argument("--request-client-certificate",action="store_true")
    p.add_argument("--certificate-client",type=Path,help="also verify the optional native client credential executable")
    p.add_argument("--client-intermediate",action="store_true",help="issue its credential using an intermediate CA; trust only the root")
    options=p.parse_args()
    if options.client_intermediate and options.certificate_client is None:
        p.error("--client-intermediate requires --certificate-client")
    qualify(options.client.resolve(),options.apiserver.resolve(),options.etcd.resolve(),options.out.resolve(),
            options.request_client_certificate,options.certificate_client.resolve() if options.certificate_client else None,
            options.client_intermediate)
