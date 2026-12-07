#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2022 Muhammad H. Ali (mali5820k)
# SPDX-License-Identifier: MIT
"""Exercise PKIX validation and hostname checking on a disposable loopback registry."""
import argparse
from datetime import datetime, timedelta, timezone
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import subprocess
import tempfile

spec=importlib.util.spec_from_file_location('registry_test',Path(__file__).with_name('native-client.py'))
fixture=importlib.util.module_from_spec(spec);spec.loader.exec_module(fixture)


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('cli',type=Path);p.add_argument('--out',type=Path,required=True)
    args=p.parse_args();cli=args.cli.resolve();out=args.out.resolve();out.mkdir(exist_ok=True,parents=True)
    outcomes={}
    with tempfile.TemporaryDirectory(dir=out) as tmp:
        d=Path(tmp)
        def openssl(*args):
            subprocess.run(['openssl',*args],cwd=d,check=True,capture_output=True)
        def key(name):
            openssl('genpkey','-algorithm','EC','-pkeyopt','ec_paramgen_curve:P-256','-out',name+'.key')
        def csr(name):
            key(name);openssl('req','-new','-key',name+'.key','-subj','/CN='+name,'-out',name+'.csr')
        key('root');openssl('req','-x509','-new','-key','root.key','-days','2','-subj','/CN=Test Root',
                           '-addext','basicConstraints=critical,CA:TRUE,pathlen:1',
                           '-addext','keyUsage=critical,keyCertSign,cRLSign','-out','root.pem')
        csr('issuer');(d/'issuer.ext').write_text('basicConstraints=critical,CA:TRUE,pathlen:0\nkeyUsage=critical,keyCertSign,cRLSign\n')
        openssl('x509','-req','-in','issuer.csr','-CA','root.pem','-CAkey','root.key','-days','2','-set_serial','2',
                '-extfile','issuer.ext','-out','issuer.pem')
        (d/'ca.conf').write_text('[ca]\ndefault_ca=auth\n[auth]\nnew_certs_dir=issued\ndatabase=issued.db\nserial=serial\ncertificate=issuer.pem\nprivate_key=issuer.key\ndefault_md=sha256\npolicy=names\n[names]\ncommonName=supplied\n')
        (d/'issued').mkdir();(d/'issued.db').touch();(d/'serial').write_text('03\n')
        def issued(name,start,end,purpose,san):
            csr(name)
            (d/'leaf.ext').write_text('[leaf]\nbasicConstraints=critical,CA:FALSE\nkeyUsage=critical,digitalSignature\nextendedKeyUsage='+purpose+'\nsubjectAltName='+san+'\n')
            now=datetime.now(timezone.utc)
            dates=[(now+offset).strftime('%Y%m%d%H%M%SZ') for offset in (start,end)]
            openssl('ca','-batch','-notext','-config','ca.conf','-extfile','leaf.ext','-extensions','leaf','-startdate',dates[0],
                    '-enddate',dates[1],'-in',name+'.csr','-out',name+'.pem')
            (d/(name+'.chain')).write_bytes((d/(name+'.pem')).read_bytes()+(d/'issuer.pem').read_bytes())
        valid=(-timedelta(minutes=5),timedelta(hours=12))
        issued('valid',*valid,'serverAuth','DNS:localhost,IP:127.0.0.1')
        issued('wrongname',*valid,'serverAuth','DNS:elsewhere.invalid')
        issued('clientonly',*valid,'clientAuth','DNS:localhost')
        issued('expired',-timedelta(days=2),-timedelta(days=1),'serverAuth','DNS:localhost')
        issued('future',timedelta(hours=2),timedelta(hours=3),'serverAuth','DNS:localhost')
        responses={'/index':b'HTTP/1.1 200 OK\r\nContent-Length: '+str(len(fixture.HEADER)).encode()+b'\r\n\r\n'+fixture.HEADER}
        for tag,cert,hostname,should_pass in [
                ('complete DNS chain','valid.chain','localhost',True),('IP subject alternative name','valid.chain','127.0.0.1',True),
                ('missing intermediate','valid.pem','localhost',False),('wrong DNS name','wrongname.chain','localhost',False),
                ('client-only EKU','clientonly.chain','localhost',False),('expired leaf','expired.chain','localhost',False),
                ('future-dated leaf','future.chain','localhost',False)]:
            with fixture.registry(responses,d/cert,d/(cert.split('.')[0]+'.key')) as port:
                result=subprocess.run([cli,'--registry',f'https://{hostname}:{port}','search'],capture_output=True,timeout=15,
                                      env=dict(os.environ,PATH=str(d/'empty'),CLYTHP_CA_FILE=str(d/'root.pem')))
                if (result.returncode==0)!=should_pass:raise RuntimeError(f'{tag}: {result.stderr!r}')
                outcomes[tag]='accepted' if should_pass else 'rejected'
    (out/'certificate-validation.json').write_text(json.dumps(dict(tlsProvider='OpenSSL 3.5.9, static x86_64-linux-musl',
             executableSha256=hashlib.sha256(cli.read_bytes()).hexdigest(),outcomes=outcomes),indent=2)+'\n')
if __name__=='__main__':main()
