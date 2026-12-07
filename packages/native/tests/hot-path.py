# SPDX-FileCopyrightText: 2022 Muhammad H. Ali (mali5820k)
# SPDX-License-Identifier: MIT
"""Count actual allocator and failure calls per plaintext request from native return PCs."""
import argparse,bisect,collections,contextlib,json,os,socket,subprocess,sys
from pathlib import Path
root=Path(__file__).resolve().parents[3]
sys.path.insert(0,str(root/'benchmarks/harness/h2'))
from benchmark_h2o import batch
from wire import fresh_client

def trial(exe, requests, log):
    with socket.socket() as s:
        s.bind(('127.0.0.1',0)); port=s.getsockname()[1]
    with log.open('w') as f,subprocess.Popen([exe,str(port)],stderr=f,stdout=f) as p:
        try:
            with contextlib.closing(fresh_client(p,port,log)) as c:
                for _ in range(requests//16):batch(c,16)
            p.terminate(); assert p.wait(10)==0,log
        finally:
            if p.poll() is None:p.kill();p.wait()
    sites={}
    shutdown=[]
    for line in log.read_text().splitlines():
        fields=line.split()
        if fields[:1]==['SITE']:sites[int(fields[1],16)]=list(map(int,fields[2:]))
        if fields[:1]==['HEAP']:shutdown.append(fields[1])
    assert shutdown==['live=0'], (log,shutdown)
    assert sites
    return sites

if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('directory',type=Path);parser.add_argument('--requests',type=int,default=8192)
    args=parser.parse_args();d=args.directory.resolve()
    assert args.requests>0 and args.requests%16==0
    lo=trial(d/'server-audit',128,d/'short.log')
    hi=trial(d/'server-audit',128+args.requests,d/'long.log')
    symbols=[]
    for l in (d/'symbols.txt').read_text().splitlines():
        parts=l.split()
        if len(parts)==3 and parts[1].lower()=='t':symbols.append((int(parts[0],16),parts[2]))
    symbols.sort(); addrs=[s[0] for s in symbols]
    byfn=collections.defaultdict(lambda:[0]*5)
    for pc in set(lo)|set(hi):
        fn=symbols[bisect.bisect_right(addrs,pc-1)-1][1]
        for i,(a,b) in enumerate(zip(lo.get(pc,[0]*5),hi.get(pc,[0]*5))): byfn[fn][i]+=b-a
    tags=['malloc','calloc','realloc','free','failureRead']
    rows={k:dict(zip(tags,[round(x/args.requests,5) for x in v])) for k,v in byfn.items() if any(v)}
    result={'requests':args.requests,'counters':dict(zip(tags,[sum(v[i] for v in byfn.values())/args.requests for i in range(5)])),
            'perRequestByFunction':rows}
    (d/'counts.json').write_text(json.dumps(result,indent=2)+'\n')
    print(result['counters'])
    for k in sorted(rows,key=lambda k:-sum(rows[k].values()))[:16]: print(k,rows[k])
