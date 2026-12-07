# SPDX-FileCopyrightText: 2022 Muhammad H. Ali (mali5820k)
# SPDX-License-Identifier: MIT
"""Time the pinned identifier workload end-to-end with a byte-for-byte output oracle."""
import json
import os
import random
import subprocess
import sys
import time
from pathlib import Path
from measure import ROOT, WORK, sha
from candidates import old

lane=sys.argv[1];dest=Path(sys.argv[2]);corpus=ROOT/'.build/storage-proof'
os.sched_setaffinity(0,{2})
assert (corpus/'source-index.input').read_bytes()==old.pinned('source-index.input')
expected=old.pinned('expected-index')
cmd={'production':[WORK/'production-ordered-families'],lane:[WORK/(lane+'-ordered-families')],'std':[WORK/'std-application','families']}
rows=[];rng=random.Random(370331)
for b in range(24):
    order=list(cmd);rng.shuffle(order)
    for name in order:
        start=time.perf_counter_ns();p=subprocess.run(cmd[name],cwd=corpus,capture_output=True,check=True);ns=time.perf_counter_ns()-start
        assert p.stdout==expected,(name,len(p.stdout),len(expected))
        rows.append(dict(block=b,lane=name,case='identifier-family',nsPerOp={'program':ns}))
with dest.open('x') as f:
    json.dump(dict(samples=rows,blocks=23,warmupBlock=0,cpu=2,seed=370331,oracle=sha(corpus/'expected-index'),input=sha(corpus/'source-index.input'),executables={l:sha(c[0]) for l,c in cmd.items()}),f)
