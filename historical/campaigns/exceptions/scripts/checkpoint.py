#!/usr/bin/env python3
import argparse,datetime,hashlib,io,json,tarfile,tempfile
from pathlib import Path
p=argparse.ArgumentParser();p.add_argument('output',type=Path);p.add_argument('--status',required=True);p.add_argument('--current-results',action='store_true',help='Keep current RC results and the convergence input needed for restore; omit historical result trees');a=p.parse_args();r=Path(__file__).resolve().parents[2];files={}
skip={'.git','.build','build','dist','__pycache__','node_modules','release-out','results-runs','toolchain'}
for f in sorted(r.rglob('*')):
 rel=f.relative_to(r)
 if not f.is_file() or f.is_symlink() or any(x in skip for x in rel.parts):continue
 if str(rel)=='RELEASE_CHECKPOINT.json':continue
 if a.current_results and 'results' in rel.parts and rel.parts[:2]!=('rc','results') and str(rel)!='exceptions/results/convergence-final.json':continue
 if len(rel.parts)>1 and rel.parts[:2] in [('release','results'),('ecosystem','results'),('rvo','results'),('optimizer','results')]:continue
 if rel.parts[:2]==('exceptions','results') and f.name not in {'source-metadata.json','final-validation.json','focused-final.json','heap-final.json','guards-final.json','release-final.json','previous-oracles-final.json','runtime-stress-final.json','packet-sanitizers.json','cleanup-counterexamples.json','convergence-final.json','bootstrap-summary.json','codegen-footprint.json'}:continue
 if f.suffix in {'.ll','.s','.asm','.o','.a','.so','.log','.gz','.xz','.png','.pdf'} or f.stat().st_size>2500000:continue
 if 'restore' in f.name.lower() and f.suffix=='.json':continue
 b=f.read_bytes()
 if b[:4]==b'\x7fELF':continue
 files[str(rel)]=hashlib.sha256(b).hexdigest()
meta={'status':a.status,'created_utc':datetime.datetime.now(datetime.timezone.utc).isoformat(),'files':files}
with tarfile.open(a.output,'w:gz') as t:
 for name in files:t.add(r/name,arcname=name,recursive=False)
 for f in sorted((r/'modules').rglob('*')):
  if f.is_symlink():t.add(f,arcname=str(f.relative_to(r)),recursive=False)
 b=json.dumps(meta,indent=2).encode();m=tarfile.TarInfo('RELEASE_CHECKPOINT.json');m.size=len(b);t.addfile(m,io.BytesIO(b))
with tempfile.TemporaryDirectory() as td:
 with tarfile.open(a.output) as t:t.extractall(td,filter='data')
 for n,h in files.items():assert hashlib.sha256((Path(td)/n).read_bytes()).hexdigest()==h
print(json.dumps({'path':str(a.output.resolve()),'sha256':hashlib.sha256(a.output.read_bytes()).hexdigest(),'bytes':a.output.stat().st_size,'files':len(files)}))
