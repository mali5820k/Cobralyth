#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 Muhammad H. Ali
# SPDX-License-Identifier: MIT
"""Independently verify RSA-PSS CertificateVerify and its TLS role separation."""
import argparse,hashlib,json,subprocess,tempfile
from pathlib import Path

parser=argparse.ArgumentParser(description=__doc__)
parser.add_argument("--app",type=Path,required=True)
parser.add_argument("--out",type=Path,required=True)
parser.add_argument("--role", choices=["client", "server"],required=True)
args=parser.parse_args()
app=args.app.resolve(strict=True)
out=args.out.resolve()
out.mkdir(parents=True,exist_ok=True)
rows=[]
with tempfile.TemporaryDirectory(dir=out) as tmp:
    root=Path(tmp)
    def run(command):
        return subprocess.run(command,cwd=root,capture_output=True,timeout=20)
    for width in (2048,3072,4096):
        for cmd in (["openssl","genrsa","-out","rsa.pem",str(width)],
                    ["openssl","rsa","-in","rsa.pem","-traditional","-outform","DER","-out","server.pkcs1.der"],
                    ["openssl","pkey","-in","rsa.pem","-pubout","-out","pub.pem"]):
            run(cmd).check_returncode()
        transcript=hashlib.sha256(b"independent TLS client role test").digest()
        (root/"transcript.sha256").write_bytes(transcript)
        run([app]).check_returncode()
        signature=(root/"signature.bin").read_bytes()
        assert len(signature)==width//8
        for role,accepted in (("client",args.role=="client"),("server",args.role=="server")):
            (root/"input").write_bytes(b' '*64+b'TLS 1.3, '+role.encode()+b' CertificateVerify\x00'+transcript)
            result=run(["openssl","dgst","-sha256","-verify","pub.pem","-signature","signature.bin",
                        "-sigopt","rsa_padding_mode:pss","-sigopt","rsa_pss_saltlen:32",
                        "-sigopt","rsa_mgf1_md:sha256","input"])
            assert (result.returncode==0)==accepted,(width,role,result.stderr)
        rows.append({"rsaBits":width,"acceptedRole":args.role,"otherRoleRejected":True})
receipt={"appSha256":hashlib.sha256(app.read_bytes()).hexdigest(),"cases":rows}
(out/"qualification.json").write_text(json.dumps(receipt,indent=2)+"\n")
print("Three RSA sizes accepted only the TLS "+args.role+" transcript domain.")
