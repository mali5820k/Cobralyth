# SPDX-FileCopyrightText: 2022 Muhammad H. Ali (mali5820k)
# SPDX-License-Identifier: MIT
"""Run shuffled blocks. Each visit launches a fresh process with in-process warmups."""
import argparse
from datetime import datetime, timezone
import os
import random
import subprocess
import statistics
import time
from build import build
from pathlib import Path
from common import digest, atomic_json, CONFIG, WORK, environment, host, languages, save_raw


def search_data(seed):
    rng = random.Random(seed)
    data = bytearray(rng.randrange(1, 96) for _ in range(224 + seed % 129))
    start = 128 + seed % 32
    width = 3 + seed % 13
    data[start + 1] = 0
    needle = bytes(data[start:start + width])
    return bytes(data), needle, b"~" + needle[1:]


def checksum(case,n,seed):
    if case == 'string.counted_search':
        text, hit, miss = search_data(seed)
        return sum(text.find((hit, miss)[k & 1], k & 31) + 1
                   for k in ((i * 40503 + seed) & (n - 1) for i in range(n)))
    if case=='array.scatter': return n*(n-1)//2
    if case=='string.find': return 3*n//2
    if case=='scalar.float_recurrence':
        value=float(seed)
        for i in range(n): value=(value+((i*40503+seed)&(n-1)))*0.5
        return int(value*1024)
    if case=='scalar.recurrence':
        state=seed
        for _ in range(n): state=(state*1664525+1013904223)%2147483647
        return state
    return n


JIT_LANGUAGES = {'csharp', 'java', 'javascript'}


def steady_tail(times, width):
    """Use three adjacent windows to establish a plateau and a fourth as holdout."""
    tail = times[-4 * width:]
    if len(tail) < 4 * width or sum(tail) < 50_000_000:
        return False
    medians = [statistics.median(tail[i:i + width]) for i in range(0, len(tail), width)]
    return max(medians) <= min(medians) * 1.05


def measure_startup(data, lanes, samples, path, env, rng):
    # Zero iterations still launch the real application, read its configuration and exit.
    (path/'case.input').write_text('2 1024 173 0\n')
    data['startup'] = []
    for block in range(samples):
        order = [name for name in lanes if name in JIT_LANGUAGES and lanes[name]['status']=='built']
        rng.shuffle(order)
        for position, name in enumerate(order):
            before = time.perf_counter_ns()
            result = subprocess.run(lanes[name]['run'], cwd=path, env=env, capture_output=True, timeout=90)
            elapsed = time.perf_counter_ns()-before
            if result.returncode or result.stdout.strip():
                raise ValueError(f'{name} zero-iteration startup failed: {result.stderr[-300:]}')
            data['startup'].append(dict(language=name,block=block,position=position,ns=elapsed))


def main():
    from common import active
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--languages');ap.add_argument('--case',action='append',default=[])
    ap.add_argument('--category',action='append',default=[]);ap.add_argument('--sizes',nargs='+',type=int,default=CONFIG['sizes'])
    ap.add_argument('--warmups',type=int,default=3);ap.add_argument('--iterations',type=int,default=2)
    ap.add_argument('--samples',type=int,default=7);ap.add_argument('--seed',type=int,default=CONFIG['seed'])
    ap.add_argument('--cpu',type=int,default=min(os.sched_getaffinity(0)))
    ap.add_argument('--jit-startup',action='store_true',help='measure fresh-process launch, input parsing and exit separately')
    ap.add_argument('--steady-window',type=int,default=0,help='check four consecutive JIT timing windows; minimum 8 iterations per window')
    ap.add_argument('--manifest', type=Path)
    ap.add_argument('--checkpoint-dir', type=Path)
    a=ap.parse_args(); machine=host()
    if a.steady_window and (a.steady_window<8 or a.iterations<4*a.steady_window):
        ap.error('steady-state verification requires four windows of at least 8 measured iterations')
    cases=[c for c in CONFIG['cases'] if (not a.case or c['id'] in a.case) and (not a.category or c['id'].split('.')[0] in a.category)]
    if not cases or set(a.case)-{c['id'] for c in cases} or set(a.sizes)-set(CONFIG['sizes']) or not 0<=a.seed<65536 or min(a.iterations,a.samples)<1 or a.warmups<0 or a.cpu not in machine['affinity']:
        ap.error('unsupported selection, CPU, size, seed or repeat count')
    selected=languages(a.languages)
    if a.manifest:
        import json
        catalog=json.loads(a.manifest.read_text())
        lanes={k:catalog[k] for k in selected}
        for k,rec in lanes.items():
            for file,sha in rec.get('artifacts_sha256',{}).items():
                if digest(WORK/'apps'/k/file)!=sha:raise ValueError('Changed executable: '+k+'/'+file)
    else:
        lanes=build(selected)
    env=environment();rng=random.Random(a.seed)
    data=dict(schema=1,jit_phases_version=2,kind='idiomatic',utc=datetime.now(timezone.utc).isoformat(),host=machine,
              settings={k:v for k,v in vars(a).items() if k not in ('manifest','checkpoint_dir')},lanes=lanes,cases=cases,rows=[])
    import tempfile
    with tempfile.TemporaryDirectory(dir=WORK,prefix='run-') as scratch:
        import json
        path=Path(scratch);os.sched_setaffinity(0,{a.cpu})
        if a.jit_startup:
            startup=a.checkpoint_dir/'startup.json' if a.checkpoint_dir else None
            if startup and startup.exists():data['startup']=json.loads(startup.read_text())
            else:
                measure_startup(data,lanes,a.samples,path,env,random.Random(a.seed))
                if startup:atomic_json(startup,data['startup'])
        stable = {}
        if any(c['id']=='string.counted_search' for c in cases):
            for name, data_bytes in zip(('haystack','hit','miss'),search_data(a.seed),strict=True):
                (path/(name+'.bin')).write_bytes(data_bytes)
        for c in cases:
            for n in a.sizes:
                answer=checksum(c['id'],n,a.seed);count=n*(2 if c['code'] in (1,11) else 1)
                for block in range(a.samples):
                    eligible = c.get('languages')
                    order=[k for k,v in lanes.items() if v['status']=='built' and (eligible is None or v['language'] in eligible)]
                    rng.shuffle(order)
                    saved=a.checkpoint_dir/f"{c['id']}-{n}-{block}.json" if a.checkpoint_dir else None
                    if saved and saved.exists():
                        completed=json.loads(saved.read_text())
                        data['rows'].extend(completed['rows'])
                        for lang,value in completed['steady'].items():
                            stable.setdefault((c['id'],n,lang),[]).append(value)
                        continue
                    offset=len(data['rows'])
                    flags={}
                    for position,lang in enumerate(order):
                        active(f'{lang} {c["id"]} block {block+1}/{a.samples}')
                        rec=lanes[lang]
                        (path/'case.input').write_text(f"{c['code']} {n} {a.seed} {a.warmups+a.iterations}\n")
                        try:
                            p=subprocess.run(rec['run'],cwd=path,env=env,capture_output=True,text=True,timeout=90)
                            rows=[list(map(int,line.split())) for line in p.stdout.splitlines()]
                            if p.returncode or len(rows)!=a.warmups+a.iterations or any(ns<=0 or ops!=count or check!=answer for ns,ops,check in rows):
                                raise ValueError(f"exit {p.returncode}: {p.stdout[-180:]} {p.stderr[-180:]}")
                        except (ValueError, subprocess.TimeoutExpired, OSError) as err:
                            rec.update(status='failed',reason=f"{c['id']} n={n}: {err}");continue
                        if a.steady_window and lang in JIT_LANGUAGES:
                            key = (c['id'],n,lang)
                            flags[lang]=steady_tail([v[0] for v in rows[a.warmups:]],a.steady_window)
                            stable.setdefault(key,[]).append(flags[lang])
                        for idx,(ns,ops,check) in enumerate(rows):
                            data['rows'].append(dict(case=c['id'],size=n,language=lang,block=block,position=position,
                                iteration=idx,phase=('cold' if idx==0 else 'warming') if idx<a.warmups else ('cold-measured' if idx==0 else 'measured'),
                                ns=ns,operations=ops,checksum=check))
                    if saved and all(lanes[k]['status']!='failed' for k in order):
                        atomic_json(saved,dict(rows=data['rows'][offset:],steady=flags))
                        atomic_json(a.checkpoint_dir/'partial.json',data)
        if a.steady_window:
            data['steady_checks'] = [dict(case=c,size=n,language=lang,passed=sum(flags),blocks=a.samples,
                    verified=len(flags)==a.samples and all(flags)) for (c,n,lang),flags in stable.items()]
    data['unsupported']={c['id']:{k:reason for k,reason in c.get('unsupported',{}).items() if k in lanes} for c in cases if c.get('unsupported')}
    for missing in data['unsupported'].values():
        if 'csharp' in missing and 'csharp-aot' in lanes:
            missing['csharp-aot']=missing['csharp']
    save_raw(data)
    for case,missing in data['unsupported'].items():
        for lang,reason in missing.items(): print(lang,case,'unavailable:',reason)
    for key,rec in lanes.items():print(key,rec['status'],rec.get('reason',''))
    return int(any(r['status']=='failed' for r in lanes.values()))
if __name__=='__main__':raise SystemExit(main())
