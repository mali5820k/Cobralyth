#!/usr/bin/env python3
"""Small source/current-results archive with exact extraction verification."""
import argparse,hashlib,json,tarfile,tempfile
from pathlib import Path
ROOT=Path(__file__).resolve().parents[3]
p=argparse.ArgumentParser();p.add_argument('--output',type=Path,required=True);a=p.parse_args();a.output.parent.mkdir(parents=True,exist_ok=True);name=a.output.name.removesuffix('.tar.gz');files=[]
for f in sorted(ROOT.rglob('*')):
 if not f.is_file() or f.is_symlink():continue
 rel=f.relative_to(ROOT)
 if any(x in {'.git','build','.build','dist','__pycache__','node_modules','rejected'} for x in rel.parts):continue
 if 'results' in rel.parts and not str(rel).startswith('og/production-propagation/results/'):continue
 if f.suffix in {'.ll','.bc','.o','.a','.so','.pyc','.log','.gz','.xz','.zip'} or f.stat().st_size>5_000_000:continue
 with f.open('rb') as stream:
  if stream.read(4)==b'\x7fELF':continue
 files.append((f,rel))
hashes={str(rel):hashlib.sha256(f.read_bytes()).hexdigest() for f,rel in files}
with tarfile.open(a.output,'w:gz') as tar:
 for f,rel in files:
  info=tar.gettarinfo(str(f),arcname=name+'/'+str(rel));info.uid=0;info.gid=0;info.uname='';info.gname=''
  with f.open('rb') as source:tar.addfile(info,source)
with tempfile.TemporaryDirectory() as d:
 with tarfile.open(a.output) as tar:tar.extractall(d,filter='data')
 for rel,digest in hashes.items():assert hashlib.sha256((Path(d)/name/rel).read_bytes()).hexdigest()==digest,rel
print(json.dumps({'archive':str(a.output.resolve()),'bytes':a.output.stat().st_size,'sha256':hashlib.sha256(a.output.read_bytes()).hexdigest(),'restoredFiles':len(files)}))
