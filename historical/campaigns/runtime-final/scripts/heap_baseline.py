"""Exact process-lifetime native numeric table accounting, not a leak allowance.

Four module globals initialized in __clyth_init_globals: 1336 uint64 powers,
64 uint64 powers, 20 uint64 decimal powers and 23 float64 powers. Each intrinsic
array has a 16-byte header. Allocation-origin tracing established these eight
survivors. Other tests continue to require zero, and dynamic stress checks its
warm baseline on every round. No arbitrary size/count tolerance is permitted.
"""
import re

def json_global_heap_only(stderr):
 totals=re.findall(r'^HEAP_FINAL (-?\d+) (-?\d+)$',stderr,re.M)
 bins={int(k):int(v) for k,v in re.findall(r'^HEAP_BIN (\d+) (-?\d+)$',stderr,re.M)}
 return totals==[('8','11608')] and bins=={16:4,160:1,184:1,512:1,1024:1}
