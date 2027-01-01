# SPDX-FileCopyrightText: 2026 Muhammad H. Ali
# SPDX-License-Identifier: MIT
"""Verify the shipped CertificateVerify utility with an independent OpenSSL peer."""
import argparse,hashlib,json,subprocess,tempfile
from pathlib import Path
ap=argparse.ArgumentParser(description=__doc__);ap.add_argument('--app',type=Path,required=True);ap.add_argument('--out',type=Path,required=True);a=ap.parse_args()
exe=a.app.resolve();out=a.out.resolve();out.mkdir(exist_ok=True,parents=True);rows=[]
with tempfile.TemporaryDirectory(prefix='signer-',dir=out) as temp:
 d=Path(temp)
 def run(cmd,code=0):
  p=subprocess.run(cmd,cwd=d,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,timeout=30)
  if p.returncode!=code:raise RuntimeError((cmd,p.returncode,p.stdout.decode()[-500:]))
 for bits in (2048,3072,4096):
  run(['openssl','genpkey','-algorithm','RSA','-pkeyopt','rsa_keygen_bits:'+str(bits),'-out','private.pem'])
  run(['openssl','rsa','-in','private.pem','-traditional','-outform','DER','-out','key.der'])
  run(['openssl','pkey','-in','private.pem','-pubout','-out','public.pem'])
  h=hashlib.sha256(b'test transcript').digest(); (d/'digest').write_bytes(h)
  (d/'message').write_bytes(64*b' '+b'TLS 1.3, server CertificateVerify\0'+h)
  run([exe,'key.der','digest','signature'])
  assert len((d/'signature').read_bytes())==bits//8
  reference=['openssl','dgst','-sha256','-verify','public.pem','-signature','signature','-sigopt','rsa_padding_mode:pss','-sigopt','rsa_pss_saltlen:32','-sigopt','rsa_mgf1_md:sha256','message']
  run(reference);(d/'message').write_bytes((d/'message').read_bytes()+b'X');run(reference,1)
  rows.append(str(bits)+' RSA-PSS CertificateVerify independently verified and mutated message rejected')
 for n in (0,31,33,8192):
  (d/'digest').write_bytes(bytes(n));(d/'signature').write_bytes(b'existing')
  run([exe,'key.der','digest','signature'],2);assert (d/'signature').read_bytes()==b'existing'
  rows.append('invalid digest '+str(n)+' leaves output untouched')
 (d/'digest').write_bytes(bytes(32)); (d/'key.der').write_bytes(b'bad')
 run([exe,'key.der','digest','signature'],1);assert(d/'signature').read_bytes()==b'existing';rows.append('malformed key leaves output untouched')
(out/'qualification.json').write_text(json.dumps({'program':hashlib.sha256(exe.read_bytes()).hexdigest(),'openssl':subprocess.check_output(['openssl','version'],text=True).strip(),'cases':rows},indent=2)+'\n');print(len(rows),'signer checks passed')
