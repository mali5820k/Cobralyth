#!/usr/bin/env python3
"""Summarize test-only stage/allocation counters without treating them as timings."""
import argparse,json,re,statistics
from pathlib import Path
p=argparse.ArgumentParser();p.add_argument('directory',type=Path);p.add_argument('--out',type=Path,required=True);p.add_argument('--separate-write-lanes',nargs='*',default=[],help='Lanes whose legacy response formatting stage excludes the native write');a=p.parse_args();records=[]
names=['request_read_including_recv','route_dispatch_including_handler','response_prepare_including_write','native_write','cache_miss_header_format','native_recv','native_accept','native_close','request_iteration_including_cleanup']
measurements=json.loads((a.directory/'results.json').read_text())['samples']
for path in sorted(a.directory.glob('*.txt')):
 text=path.read_text();stages={int(i):dict(calls=int(n),cpu_ns=int(t),allocations=int(c),requested_bytes=int(b)) for i,n,t,c,b in re.findall(r'^RC_STAGE (\d+) (\d+) (\d+) (\d+) (\d+)$',text,re.M)}
 if not stages:continue
 count=stages[1]['calls'];heap=list(map(int,re.search(r'^RC_HEAP (\d+) (\d+) (\d+) (\d+)$',text,re.M).groups()));assert heap[0]==heap[1]==0,(path,heap)
 separate=path.stem.rsplit('-',2)[1] in a.separate_write_lanes
 local_names=list(names)
 if separate:local_names[2]='response_format_without_write'
 row=dict(sample=path.stem,requests_including_warmup=count,response_stage_includes_write=not separate,heap_final_allocations=heap[0],heap_final_bytes=heap[1],total_allocations_per_request=heap[2]/count,total_requested_bytes_per_request=heap[3]/count,stages={})
 for i,value in stages.items():row['stages'][local_names[i]]={**value,'cpu_ns_per_request':value['cpu_ns']/count,'allocations_per_request':value['allocations']/count,'requested_bytes_per_request':value['requested_bytes']/count}
 if 8 in stages:
  accounted=stages[0]['cpu_ns']+stages[1]['cpu_ns']+stages[2]['cpu_ns']+(stages[3]['cpu_ns'] if separate else 0)
  row['iteration_remainder_cpu_ns_per_request']=(stages[8]['cpu_ns']-accounted)/count
  measured=next(x for x in measurements if path.stem==f"{x['case']}-{x['lane']}-{x['rep']}")
  total=measured['server_cpu_seconds_including_startup_warmup_shutdown']*1e9
  row['process_cpu_ns_per_request_including_startup_shutdown']=total/count
  row['outside_iteration_cpu_ns_per_request']=(total-stages[8]['cpu_ns'])/count
  row['timer_instrumentation_allocations_per_iteration']=1
 row['parser_cpu_ns_per_request_excluding_recv']=(stages[0]['cpu_ns']-stages[5]['cpu_ns'])/count
 row['response_cpu_ns_per_request_excluding_write']=(stages[2]['cpu_ns']-(0 if separate else stages[3]['cpu_ns']))/count
 row['surviving_external_memory_calls']={local_names[int(i)]:dict(calls=int(c),bytes=int(b)) for i,c,b in re.findall(r'^RC_MEMORY_CALLS (\d+) (\d+) (\d+)$',text,re.M)}
 row['allocation_size_bins']={local_names[i]:{int(cap):int(n) for stage,cap,n in re.findall(r'^RC_ALLOC (\d+) (\d+) (\d+)$',text,re.M) if int(stage)==i} for i in stages}
 records.append(row)
assert records
a.out.parent.mkdir(parents=True,exist_ok=True);a.out.write_text(json.dumps(dict(status='PASS',samples=records,scope='Instrumented diagnostic, not production throughput. Post-O2 allocation interception preserves compiler allocation elision. CPU clocks include instrumentation overhead. Nested stages overlap; do not sum them. Optional iteration timer adds one allocation and its destructor scaffolding per iteration, and ends after Request/Response destruction but before its own free. Memory-copy counts cover surviving external memcpy/memmove only, not inline/manual copies. Total allocations also include initialization, connection ownership and teardown. Request read includes a final empty read on disconnected connections.'),indent=2))
