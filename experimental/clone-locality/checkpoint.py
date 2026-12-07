# SPDX-FileCopyrightText: 2022 Muhammad H. Ali (mali5820k)
# SPDX-License-Identifier: MIT
"""Save exact measured private Clyth inputs, without generated machine code."""
import gzip
import hashlib
import io
import json
import tarfile
from compare import HERE, OUT, ROOT, SDK, WORK, sha

def checkpoint():
    files={}
    metadata={}
    for lane in ('inline24','inline40','batch10','batch16','band','packed','direct','partitioned'):
        sdk=WORK/(lane+'-sdk'); inputs=sdk/'inputs'
        # Only modified/new source units are needed against the qualified source release.
        for src in (inputs/'compiler').iterdir():
            if not src.is_file():continue
            public=ROOT/'compiler/selfhost'/src.name
            if not public.exists() or public.read_bytes()!=src.read_bytes():
                files[lane+'/compiler/'+src.name]=src.read_bytes()
        if (inputs/'prelude.c').is_file():files[lane+'/prelude.c']=(inputs/'prelude.c').read_bytes()
        metadata[lane]=dict(frontend=sha(sdk/'libexec/frontend'),platform=sha(sdk/'lib/platform.o'),
                            baseline=SDK.name)
    for src in sorted([*WORK.glob('*-fixed.cpp'),*WORK.glob('*-mixed.cpp'),*WORK.glob('*-legacy.cpp'),*WORK.glob('*-legacyperm.cpp'),*WORK.glob('*-scalar.cpp')]):
        files['native/'+src.name]=src.read_bytes()
    for src in sorted(HERE.iterdir()):
        if src.suffix in ('.in','.py','.cpp','.hpp','.clyth'):files['research/'+src.name]=src.read_bytes()
    archive=io.BytesIO()
    with tarfile.open(fileobj=archive,mode='w') as tar:
        for name,data in sorted(files.items()):
            info=tarfile.TarInfo(name);info.size=len(data);tar.addfile(info,io.BytesIO(data))
    payload=gzip.compress(archive.getvalue(),mtime=0)
    (OUT/'measured-source.tar.gz').write_bytes(payload)
    (OUT/'measured-source.json').write_text(json.dumps(dict(release=SDK.name,sha256=hashlib.sha256(payload).hexdigest(),sdks=metadata,
        files={k:hashlib.sha256(v).hexdigest() for k,v in sorted(files.items())}),indent=2)+'\n')

if __name__=='__main__':checkpoint()
