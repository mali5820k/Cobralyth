#!/usr/bin/env python3
import argparse,hashlib,json,tarfile,tempfile
from pathlib import Path
p=argparse.ArgumentParser();p.add_argument('--output',type=Path,required=True);a=p.parse_args();root=Path(__file__).resolve().parents[2]
excluded={'.git','.build','build','dist','__pycache__','node_modules'}
files=[]
for f in sorted(root.rglob('*')):
 if not f.is_file() or f.is_symlink():continue
 rel=f.relative_to(root)
 if any(x in excluded for x in rel.parts):continue
 if f.suffix in {'.ll','.bc','.o','.a','.so','.pyc','.log','.gz','.xz','.zip'}:continue
 if f.stat().st_size>5_000_000:continue
 with f.open('rb') as stream:
  if stream.read(4)==b'\x7fELF':continue
 files.append((f,rel))
name=a.output.name.removesuffix('.tar.gz');hashes={str(rel):hashlib.sha256(f.read_bytes()).hexdigest() for f,rel in files}
with tarfile.open(a.output,'w:gz') as tar:
 for f,rel in files:
  info=tar.gettarinfo(str(f),arcname=name+'/'+str(rel));info.uid=0;info.gid=0;info.uname='';info.gname=''
  with f.open('rb') as s:tar.addfile(info,s)
with tempfile.TemporaryDirectory() as d:
 with tarfile.open(a.output) as tar:tar.extractall(d,filter='data')
 for rel,digest in hashes.items():assert hashlib.sha256((Path(d)/name/rel).read_bytes()).hexdigest()==digest,rel
print(json.dumps({'archive':str(a.output.resolve()),'bytes':a.output.stat().st_size,'sha256':hashlib.sha256(a.output.read_bytes()).hexdigest(),'restoredFiles':len(files)}))
