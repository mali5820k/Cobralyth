#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 Muhammad H. Ali (mali5820k)
# SPDX-License-Identifier: MIT
"""Execute independent content-pinned ECDSA conformance fixtures, supplied locally."""
import argparse, hashlib, json, subprocess, tempfile
from pathlib import Path

P=Path(__file__).resolve().parents[1]
PIN='c0cfeee0654850a5f407628a00381e6e685227cd'
FILES={'ecdsa_secp256r1_sha256_test.json':'182db4f3e230f6f9fa9f800d2a614dede30284b8e8438bbfe1171905402e9332',
       'ecdsa_secp384r1_sha384_test.json':'8a5b3ae1760975143414811f13588c24d951d9d8c904195087ba327591dfe9cc'}

FILES.update({'rsa_pss_2048_sha256_mgf1_32_test.json': '7f6efafc160f4816b96cbf1c12188a31051d7e3f001e27505d9edb5f2a0e325c', 'rsa_pss_2048_sha384_mgf1_48_test.json': '66d464778b0b2f683a1d1a20e94f77e9472b8cc393b45f423fa08a48e677063c', 'rsa_signature_2048_sha256_test.json': '94a917b01ff50fb874cfc05bf29b4af44868d944a6558201cf18380da93fb393', 'rsa_signature_2048_sha384_test.json': 'c571c105d261c0ff588a2888a529f152563fb3b77894b7620d4e4f8f934f2c1d', 'rsa_signature_2048_sha512_test.json': '16ea24b039905d054bdb6004f5fd179374e150b7b6d73a7ba654b6d00eab12ef'})

def check(work, vectors, sdk):
    def run(*args):
        subprocess.run(args,check=True,cwd=work)
    run(sdk,'build-module',P,'--name','clyth-tls','-o','clyth-tls.cmod')
    run(sdk,'build',P/'tests/proof.clyth','--module','clyth-tls=clyth-tls.cmod','-o','proof')
    result={}
    for name,digest in FILES.items():
        raw=(vectors/name).read_bytes()
        if hashlib.sha256(raw).hexdigest()!=digest:raise ValueError(name)
        d=json.loads(raw); totals={'valid':0,'invalid':0,'acceptable':0,'unsupportedExponent':0}
        for group in d['testGroups']:
            key=group['publicKey']
            if 'uncompressed' in key: public=bytes.fromhex(key['uncompressed'])
            else:
                if int(key['publicExponent'],16)!=65537:
                    totals['unsupportedExponent']+=len(group['tests']);continue
                public=int(key['modulus'],16).to_bytes(256,'big')
                (work/'mode.bin').write_bytes(bytes([int('rsa_pss_' in name),int(group['sha'][4:])//8]))
            (work/'point.bin').write_bytes(public)
            for case in group['tests']:
                for dst,field in [('message.bin','msg'),('sig.bin','sig')]:
                    (work/dst).write_bytes(bytes.fromhex(case[field]))
                status=subprocess.run([work/'proof'],cwd=work,capture_output=True,timeout=5).returncode
                expected=case['result']
                if status not in (0,1) or (expected!='acceptable' and (status==0)!=(expected=='valid')):
                    raise AssertionError((name,case['tcId'],expected,status))
                totals[expected]+=1
        assert sum(totals.values())==d['numberOfTests']
        result[name]={'sha256':digest,'cases':totals}
    return {'source':'https://github.com/C2SP/wycheproof','revision':PIN,'files':result,
            'moduleSha256':hashlib.sha256((work/'clyth-tls.cmod').read_bytes()).hexdigest()}
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--out',type=Path,required=True);p.add_argument('--vectors',type=Path,required=True)
    p.add_argument('--compiler',type=Path,required=True)
    a=p.parse_args();a.out.mkdir(exist_ok=True,parents=True)
    with tempfile.TemporaryDirectory(dir=a.out.resolve()) as tmp:r=check(Path(tmp),a.vectors.resolve(),a.compiler.resolve())
    (a.out/'wycheproof.json').write_text(json.dumps(r,indent=2)+'\n');print(r['files'])
