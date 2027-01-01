#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 Muhammad H. Ali
# SPDX-License-Identifier: MIT
"""Compare a locally provisioned complete-CRL profile with OpenSSL on a disposable PKI."""
import argparse
import datetime
import hashlib
import json
from pathlib import Path
import subprocess
import tempfile

MOD = Path(__file__).resolve().parents[1]
HOST = "service.example.test"

def qualify(work, compiler):
    def run(*args, check=True):
        return subprocess.run(args, cwd=work, check=check, capture_output=True)
    def ssl(*args):
        return run("openssl", *args).stdout
    def write(name, data):
        (work / name).write_text(data)
    def blob(path):
        return (work / path).read_bytes()
    def issue(name, parent=None, usage="critical,keyCertSign,cRLSign", policy=None):
        ssl("req", "-new", "-newkey", "ec", "-pkeyopt", "ec_paramgen_curve:prime256v1", "-noenc",
            "-subj", "/CN="+name, "-keyout", name+".key", "-out", name+".csr")
        names = "subjectAltName=DNS:"+HOST+"\nextendedKeyUsage=serverAuth\n" if "digitalSignature" in usage else ""
        policy_ext = "certificatePolicies="+policy+"\n" if policy else ""
        write(name+".ext", "basicConstraints=critical,CA:"+("FALSE" if names else "TRUE")+"\nkeyUsage="+usage+
              "\nsubjectKeyIdentifier=hash\nauthorityKeyIdentifier=keyid:always\n"+names+policy_ext)
        issuer = ["-CA",parent+".pem","-CAkey",parent+".key"] if parent else ["-signkey",name+".key"]
        ssl("x509","-req","-in",name+".csr",*issuer,"-days","7","-extfile",name+".ext","-set_serial",str(100+len(name)), "-out",name+".pem")
        ssl("x509","-in",name+".pem","-outform","DER","-out",name+".der")
        write(name+".db",""); write(name+".num","10\n")
        write(name+".cnf","[ca]\ndefault_ca=issuer\n[issuer]\ncertificate="+name+".pem\nprivate_key="+name+
              ".key\ndatabase="+name+".db\ncrlnumber="+name+".num\ndefault_md=sha256\ndefault_crl_days=2\ncrl_extensions=opts\n[opts]\nauthorityKeyIdentifier=keyid:always\n")
    def gen(issuer, name, *opts):
        ssl("ca","-batch","-config",issuer+".cnf","-gencrl",*opts,"-out",name+".crlpem")
        ssl("crl","-in",name+".crlpem","-outform","DER","-out",name+".crl")
    def revoke(issuer, certificate, reason="keyCompromise"):
        ssl("ca","-batch","-config",issuer+".cnf","-revoke",certificate+".pem","-crl_reason",reason)
    run(compiler,"build-module",MOD,"--name","clyth-tls","-o","clyth-tls.cmod")
    run(compiler,"build",MOD/"tests/client.clyth","--module","clyth-tls=clyth-tls.cmod","-o","client")
    issue("anchor"); issue("issuer","anchor",policy="1.2.3.4"); issue("leaf","issuer","critical,digitalSignature",policy="1.2.3.4")
    issue("foreign"); issue("nocrla","anchor","critical,keyCertSign"); issue("nocrleaf","nocrla","critical,digitalSignature")
    # Save the DER names used by the CLI separately. The leaf and root input names
    # are reused for each test and must never overwrite the generated originals.
    records={n:blob(n+".der") for n in ("anchor","issuer","leaf","foreign","nocrla","nocrleaf")}
    gen("anchor","root-ok"); gen("issuer","issuer-ok"); gen("foreign","other"); gen("nocrla","illegal")
    revoke("issuer","leaf"); gen("issuer","revoked-leaf")
    revoke("anchor","issuer"); gen("anchor","revoked-issuer")
    now=datetime.datetime.now(datetime.timezone.utc).replace(microsecond=0)
    gen("issuer","future","-crl_lastupdate",(now+datetime.timedelta(hours=5)).strftime("%Y%m%d%H%M%SZ"),
        "-crl_nextupdate",(now+datetime.timedelta(days=2)).strftime("%Y%m%d%H%M%SZ"))
    gen("issuer","stale","-crl_lastupdate",(now-datetime.timedelta(days=3)).strftime("%Y%m%d%H%M%SZ"),
        "-crl_nextupdate",(now-datetime.timedelta(days=1)).strftime("%Y%m%d%H%M%SZ"))
    altered=bytearray(blob("issuer-ok.crl")); altered[-1]^=1; (work/"bad.crl").write_bytes(altered)
    ssl("crl","-inform","DER","-in","bad.crl","-out","bad.crlpem")
    results=[]
    def case(label, selected, goal, pem_goal=None, leaf="leaf", issuer="issuer", hostname=HOST, extra=b""):
        for dst,n in (("leaf.der",leaf),("pool.der",issuer),("root.der","anchor")): (work/dst).write_bytes(records[n])
        (work/"crls.der").write_bytes(b"".join(blob(n+".crl") for n in selected)+extra)
        result=run(work/"client",hostname,now.strftime("%Y%m%d%H%M%SZ"),"crl",check=False)
        if result.returncode not in (0,1) or (result.returncode==0)!=goal:
            raise RuntimeError((label,result.returncode,result.stdout,result.stderr))
        oracle=None
        if pem_goal is not None:
            (work/"crls.pem").write_bytes(b"".join(blob(n+".crlpem") for n in selected))
            ref=run("openssl","verify","-attime",str(int(now.timestamp())),"-no-CApath","-no-CAstore","-CAfile","anchor.pem",
                    "-untrusted",issuer+".pem","-verify_hostname",hostname,"-purpose","sslserver","-crl_check_all","-CRLfile","crls.pem",leaf+".pem",check=False)
            oracle=ref.returncode==0
            if oracle!=pem_goal: raise RuntimeError((label,ref.stderr))
        results.append(dict(case=label,nativeAccepted=goal,opensslAccepted=oracle))
    case("complete direct ECDSA CRLs",["root-ok","issuer-ok"],True,True)
    case("order independent",["issuer-ok","root-ok"],True,True)
    case("additional disjoint issuer",["other","issuer-ok","root-ok"],True,True)
    case("leaf revoked",["root-ok","revoked-leaf"],False,False)
    case("intermediate revoked",["revoked-issuer","issuer-ok"],False,False)
    case("wrong issuer",["other","root-ok"],False,False)
    case("missing leaf status",["root-ok"],False,False)
    case("missing intermediate status",["issuer-ok"],False,False)
    case("empty snapshot",[],False)
    case("expired snapshot",["stale","root-ok"],False,False)
    case("future snapshot",["future","root-ok"],False,False)
    case("signature failure",["bad","root-ok"],False,False)
    case("ambiguous valid issuer snapshots",["issuer-ok","revoked-leaf","root-ok"],False)
    case("trailing DER",["root-ok","issuer-ok"],False,extra=b"\x30\x01")
    case("CA lacks cRLSign",["root-ok","illegal"],False,False,"nocrleaf","nocrla")
    case("unrelated hostname",["root-ok","issuer-ok"],False,False,hostname="outside.example.test")
    return dict(schemaVersion=1,peer=ssl("version").decode().strip(),compiler=json.loads(run(compiler,"--metadata").stdout)["release"],
                moduleSha256=hashlib.sha256(blob("clyth-tls.cmod")).hexdigest(),cases=results)
if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("--out",type=Path,required=True)
    p.add_argument("--compiler",type=Path,required=True);args=p.parse_args()
    args.out.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory(dir=args.out.resolve()) as folder:
        data=qualify(Path(folder),args.compiler.resolve())
    (args.out/"crl-qualification.json").write_text(json.dumps(data,sort_keys=True,indent=2)+"\n")
    print(len(data["cases"]),"CRL checks passed")
