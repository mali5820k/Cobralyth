#!/usr/bin/env python3
"""Summarize instrumented web stage counts; never treat these as production rps."""
import argparse,json,re
from pathlib import Path
p=argparse.ArgumentParser();p.add_argument('directory',type=Path);p.add_argument('--out',type=Path,required=True);a=p.parse_args();rows=[]
for f in sorted(a.directory.glob('*.txt')):
 text=f.read_text();st={int(i):[int(n),int(t),int(alloc),int(b)] for i,n,t,alloc,b in re.findall(r'^RC_STAGE (\d+) (\d+) (\d+) (\d+) (\d+)$',text,re.M)}
 if not st:continue
 n=st[1][0];heap=list(map(int,re.search(r'^RC_HEAP (\d+) (\d+) (\d+) (\d+)$',text,re.M).groups()));assert heap[:2]==[8,11608],(f,heap)
 rows.append(dict(sample=f.stem,requests=n,parser_excluding_recv_ns=(st[0][1]-st[5][1])/n,parser_allocations=st[0][2]/n,route_and_handler_ns=st[1][1]/n,route_and_handler_allocations=st[1][2]/n,recv_ns=st[5][1]/n,send_ns=st[3][1]/n,response_without_send_ns=(st[2][1]-st[3][1])/n,iteration_ns=st[8][1]/n,total_allocations_per_request=heap[2]/n,numeric_global_allocations=heap[0],numeric_global_bytes=heap[1],stages=st))
assert rows;a.out.write_text(json.dumps(dict(status='PASS',samples=rows,scope='Instrumented thread CPU time, nested stages overlap; parser includes representation and cleanup. Eight known module-global numeric allocations remain; no dynamic document/request leak. Not production latency or throughput. Readiness is not separately present in the current blocking server.'),indent=2))
