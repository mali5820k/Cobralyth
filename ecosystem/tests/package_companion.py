#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2022 Muhammad H. Ali (mali5820k)
# SPDX-License-Identifier: MIT
"""One verified recovery executable; keep it separate from source checkpoints."""
import argparse,hashlib,json,shutil,tarfile,tempfile
from pathlib import Path
p=argparse.ArgumentParser();p.add_argument('--compiler',type=Path,required=True);p.add_argument('--zig',type=Path,required=True);p.add_argument('--out',type=Path,required=True);p.add_argument('--restore-receipt',type=Path);a=p.parse_args();r=Path(__file__).resolve().parents[2];proof=r/'rvo/results/convergence.json';proof=proof if proof.exists() else r/'ecosystem/results/final-convergence.json';convergence=json.loads(proof.read_text());expected=convergence['samples'][0]['stripped_sha256'];sha=hashlib.sha256(a.compiler.read_bytes()).hexdigest();assert sha==expected
with tempfile.TemporaryDirectory() as td:
 d=Path(td);(d/'bin').mkdir();(d/'licenses').mkdir();shutil.copy2(a.compiler,d/'bin/clyth-native')
 for src,dst in [(r/'LICENSE','Clyth-LICENSE'),(r/'third-party/cc/LICENSE','CC-LICENSE'),(r/'third-party/rapidhash/LICENSE','rapidhash-LICENSE'),(a.zig.resolve().parent/'LICENSE','Zig-LICENSE'),(a.zig.resolve().parent/'lib/libc/musl/COPYRIGHT','musl-COPYRIGHT'),(r/'licenses/zig-embedded/LLVM-LICENSE.txt','LLVM-LICENSE')]:shutil.copy2(src,d/'licenses'/dst)
 inputs={str(f.relative_to(r)):hashlib.sha256(f.read_bytes()).hexdigest() for f in sorted((r/'compiler/clyth').rglob('*.clyth'))}
 (d/'COMPILER.json').write_text(json.dumps({'platform':'Linux x86_64 static musl','compiler_sha256':sha,'compiler_sources_sha256':hashlib.sha256(json.dumps(inputs,sort_keys=True).encode()).hexdigest(),'toolchain':'Zig 0.16.0 required separately','production':'Core ON LLVM O2 LTO OFF MECC ON -j4','convergence':str(convergence['units'])+' exact LLVM units and identical stripped stage2/-j1/-j4 executables','purpose':'Verified self-hosted recovery seed. No fresh Go-seed bootstrap was run in this pass.'},indent=2))
 if a.restore_receipt:
  receipt=json.loads(a.restore_receipt.read_text());assert receipt['status']=='PASS' and receipt['stripped_sha256']==sha
  shutil.copy2(a.restore_receipt,d/'RESTORE_FINAL.json')
 (d/'README.md').write_text('''# Verified compiler recovery companion

Extract alongside the matching source checkpoint. This archive has
one Linux x86_64 self-hosted compiler and notices, not a complete SDK install.
The separate source archive has no binaries or build trees. Zig 0.16.0 is needed.

```sh
export CLYTH_HOME=/absolute/path/to/extracted-source
export CLYTH_DISTRIBUTION_ROOT="$CLYTH_HOME"
export CLYTH_ZIG=/absolute/path/to/zig-0.16.0/zig
export CLYTH_CORE_IR=1 CLYTH_PRODUCTION_LTO=off
/absolute/path/to/companion/bin/clyth-native --core-ir-self-test
/absolute/path/to/companion/bin/clyth-native build "$CLYTH_HOME/compiler/clyth/bootstrap-v1/cmd/clyth/main.clyth" --mecc=true -j4 -o ./clyth
```

For a fresh extraction and exact IR/executable comparison:

```sh
python3 "$CLYTH_HOME/ecosystem/tests/restore_check.py" --archive /path/to/source-checkpoint.tar.gz --compiler /path/to/companion/bin/clyth-native --zig "$CLYTH_ZIG" --out /path/to/new-restore-test
```

Go recovery source remains included. A fresh Go-seed bootstrap was not run in
this pass. The restore-tested recovery route uses this companion.
''')
 with tarfile.open(a.out,'w:gz') as t:
  for f in sorted(d.rglob('*')):
   if f.is_file():t.add(f,arcname=str(f.relative_to(d)),recursive=False)
print(json.dumps({'archive':str(a.out.resolve()),'bytes':a.out.stat().st_size,'sha256':hashlib.sha256(a.out.read_bytes()).hexdigest(),'compiler_sha256':sha}))
