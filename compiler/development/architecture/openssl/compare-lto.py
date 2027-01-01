#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 Muhammad H. Ali
# SPDX-License-Identifier: MIT
"""Interleave regular and binding-only ThinLTO application builds and executions."""
import hashlib
import json
from pathlib import Path
import statistics
import subprocess as sp
import sys
import time

here = Path(__file__).resolve().parent
sdk, obj, work = [Path(p).resolve() for p in sys.argv[1:]]
work.mkdir()
modes = {'ordinary': [], 'thin': ['--link-object', obj]}
builds, sizes, samples = {}, {}, {}
def median(xs):
    q1, mid, q3 = statistics.quantiles(xs, method='inclusive')
    return dict(median=mid, q1=q1, q3=q3, samples=xs)

for source in ('adapter','write'):
    builds[source] = {mode: [] for mode in modes}
    sizes[source] = {}
    for i in range(7):
        for mode in list(modes)[::1 if i%2==0 else -1]:
            output = work/(source+'-'+mode)
            start = time.perf_counter_ns()
            sp.run([sdk/'bin/clyth','build',here/(source+'.clyth'),*modes[mode],'-o',output],
                   cwd=work,check=True)
            elapsed = (time.perf_counter_ns()-start)/1e6
            if i:
                builds[source][mode].append(elapsed)
            sizes[source][mode] = output.stat().st_size
    if (work/(source+'-ordinary')).read_bytes()==(work/(source+'-thin')).read_bytes():
        raise RuntimeError('no binary difference, check binding selection')
    builds[source] = {k:median(v) for k,v in builds[source].items()}

expected = 0
for i in range(50000):
    data=bytes([i%256])+bytes(255)
    expected += 2*hashlib.sha256(data).digest()[0]+hashlib.blake2b(data,digest_size=32).digest()[0]
for i in range(17):
    for mode in list(modes)[::1 if i%2==0 else -1]:
        check,micros=map(int,sp.check_output([work/('adapter-'+mode)],cwd=work).split())
        if check!=expected:
            raise ValueError('incorrect digest checksum')
        if i:
            samples.setdefault(mode,[]).append(micros*1000/50000)
for mode,name in zip(modes,['direct','sender']):
    (work/name).symlink_to('write-'+mode)
tls=json.loads(sp.check_output([sys.executable,'-B',here/'compare.py'],cwd=work))
report=dict(checksum=expected,buildMs=builds,bytes=sizes,
            nsPerThreeHashes={k:median(v) for k,v in samples.items()},
            nsPerTlsWrite={k:median(tls['samplesNs'][n]) for k,n in zip(modes,['direct','sender'])},
            cipher=tls['suite'],plaintextSha256=tls['verifiedSha256'])
(work/'results.json').write_text(json.dumps(report,indent=2)+'\n')
for key in ['buildMs','bytes','nsPerThreeHashes','nsPerTlsWrite']:
    print(key,json.dumps(report[key],default=str))
