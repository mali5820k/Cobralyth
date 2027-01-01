#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 Muhammad H. Ali
# SPDX-License-Identifier: MIT
"""Build the optional MemoryArena target in an isolated architecture SDK."""
from pathlib import Path
import hashlib, json, shutil, subprocess as sp, sys, tempfile
HERE=Path(__file__).resolve().parent
sdk=Path(sys.argv[1]).resolve()
def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()
base=(sdk/'target-library.json').resolve()
approvals=sdk/'target-approvals.json'
pins=json.loads(approvals.read_text())
with tempfile.TemporaryDirectory() as scratch:
    for name,audit in [('store',False),('store-audit',True)]:
        dest=sdk/'targets'/name/'1.1.0'
        dest.mkdir(parents=True,exist_ok=True)
        manifest=json.loads(base.read_bytes())
        shutil.copyfile(base.parent/'notices',dest/'notices')
        (dest/'prelude').write_bytes((base.parent/'prelude').read_bytes()+b'\n'+(HERE/'scoped-arena.clyth').read_bytes())
        obj=Path(scratch)/'arena.o'
        flags=['-DCLYTH_ARENA_PROBE','-DCLYTH_STORE_AUDIT'] if audit else []
        sp.run([sdk/'libexec/zig-c.sh','-DCLYTH_SCOPED_STORE','-DacquireDMARegion=clyth_store_open',
                '-DreleaseDMARegion=clyth_store_close',*flags,'-c',HERE/'arena-provider.c','-o',obj],check=True)
        sp.run(['ld.lld','-r',base.parent/'native',obj,'-o',dest/'native'],check=True)
        manifest.update(implementation=name,prelude=digest(dest/'prelude'),native=digest(dest/'native'))
        path=dest/'manifest.json'
        path.write_text(json.dumps(manifest,indent=2)+'\n')
        pin=digest(path)
        if pin not in pins:pins.append(pin)
        print(name,pin)
approvals.write_text(json.dumps(pins,indent=2)+'\n')
