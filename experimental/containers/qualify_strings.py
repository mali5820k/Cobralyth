# SPDX-FileCopyrightText: 2022 Muhammad H. Ali (mali5820k)
# SPDX-License-Identifier: MIT
"""Compare two immutable public SDKs with native STC, validating every timed result."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import random
import re
import statistics
import subprocess
import time
from measure import corpus, toolchain
from build import ROOT, HERE, sha


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("reference", type=Path)
    ap.add_argument("candidate", type=Path)
    ap.add_argument("out", type=Path)
    ap.add_argument("--cpu", type=int, default=min(os.sched_getaffinity(0)))
    ap.add_argument("--pairs", type=int, default=18)
    args = ap.parse_args()
    area = args.out.resolve()
    area.mkdir(parents=True, exist_ok=False)
    env = toolchain()
    for key, dirname in [('TMPDIR','tmp'),('ZIG_LOCAL_CACHE_DIR','zig-local'),('ZIG_GLOBAL_CACHE_DIR','zig-global')]:
        folder = area/'.build'/dirname
        folder.mkdir(parents=True)
        env[key] = str(folder)

    def run(argv):
        return subprocess.run(argv, cwd=area, env=env, check=True, capture_output=True).stdout

    cli = {'reference':args.reference.resolve(strict=True), 'candidate':args.candidate.resolve(strict=True)}
    src = (HERE/'tests/string-workload.clyth.in').read_text()
    for key, value in json.loads((HERE/'tests/string-lanes.json').read_text())['clyth-production'].items():
        src = src.replace(key,value)
    (area/'string.clyth').write_text(src)
    corpus_data = b''.join(bytes([len(r)])+r for r in corpus())
    source_dirs = [ROOT/'compiler/selfhost', ROOT/'packages/native/h2o']
    data = b'\n'.join((d/f).read_bytes() for d in source_dirs for f in (d/'sources.txt').read_text().splitlines())
    (area/'source-index.input').write_bytes(data)
    words = {}
    for word in re.findall(rb'[A-Za-z_][A-Za-z_0-9]*',data):
        key = re.sub(rb'[0-9]', b'#', word.lower())
        rec = words.setdefault(key,[word,0])
        rec[1] += 1
    expected = b''.join(w+b' '+str(n).encode()+b'\n' for w,n in words.values())
    template = (HERE/'tests/source-index.clyth').read_text()
    statement = '    string folded=spelling.lowercase();'
    assert template.count(statement)==1
    (area/'families.clyth').write_text(template.replace(statement,(HERE/'tests/identifier-family-key.clyth.in').read_text()))
    for name, compiler in cli.items():
        for app in ('families','string'):
            run([compiler,'build',app+'.clyth','-o',app+'-'+name,'--emit-llvm',app+'-'+name+'.ll'])
    stc = ROOT/'third-party/experimental/stc'
    cc = cli['reference'].parents[1]/'libexec/zig-c.sh'
    run([cc,'-O2','-g0','-DNDEBUG','-I'+str(stc/'include'),HERE/'controls/string.c',stc/'src/cstr_core.c',stc/'src/cstr_misc.c','-o','string-native-stc'])
    rows = []
    for series,seed in [('primary',941),('confirmation',1369)]:
        rng = random.Random(seed)
        for op,case in enumerate(['copy','concat','search','slice','families'],1):
            lanes = list(cli)
            if case != 'families':
                lanes.append('native-stc')
            (area/'corpus.bin').write_bytes(bytes([op])+corpus_data)
            ref = None
            for block in range(args.pairs+1):
                rng.shuffle(lanes)
                for lane in lanes:
                    exe = area/(('families-' if case=='families' else 'string-')+lane)
                    before = time.monotonic_ns()
                    result = run(['taskset','-c',str(args.cpu),exe])
                    if case=='families':
                        ns, n = time.monotonic_ns()-before, 1
                        if result != expected:
                            raise ValueError('identifier family output mismatch')
                    else:
                        ns,n,checksum = map(int,result.split())
                        if ref is None:
                            ref = (n,checksum)
                        if ref != (n,checksum) or ns<=0:
                            raise ValueError((case,lane,n,checksum,ref))
                    rows.append(dict(series=series,case=case,lane=lane,block=block,warmup=not block,ns=ns,ops=n))
    receipt = dict(rows=rows,cpu=args.cpu,release={n:p.parents[1].name for n,p in cli.items()},
                   sha256={f.name:sha(f) for f in sorted(area.iterdir()) if f.is_file()},
                   familyOutputSha256=hashlib.sha256(expected).hexdigest(),stringInputSha256=hashlib.sha256(corpus_data).hexdigest())
    (area/'receipt.json').write_text(json.dumps(receipt,indent=2)+'\n')
    for key in sorted({(r['series'],r['case'],r['lane']) for r in rows}):
        values = [r['ns']/r['ops'] for r in rows if (r['series'],r['case'],r['lane'])==key and not r['warmup']]
        print(*key,statistics.median(values))

if __name__=='__main__':
    main()
