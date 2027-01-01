#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 Muhammad H. Ali
# SPDX-License-Identifier: MIT
"""Audit identical application IR from compare.py. Keep probes out of timed runs."""
import hashlib
import json
import os
from pathlib import Path
import random
import statistics
import subprocess as sp
import sys

before, after, work = (Path(p).resolve() for p in sys.argv[1:])
info = json.loads((work / 'observations.json').read_bytes())
os.sched_setaffinity(0, {info['cpu']})
ir = (work / 'after-workload.ll').read_text()
if ir != (work / 'before-workload.ll').read_text():
    raise ValueError('Expected the same frontend output for this allocator comparison')
stamp = '%r2 = call i64 @clyth_nativeMonotonicNanos()'
assert ir.count(stamp) == 1
source = ir.replace(stamp, 'call void @mark()\n  ' + stamp)
for old, new in [('malloc','count_malloc'), ('calloc','count_calloc'), ('realloc','count_realloc'), ('free','count_free')]:
    source = source.replace('@' + old + '(', '@' + new + '(')
probe = work / 'history.ll'
probe.write_text(source + '\ndeclare void @mark()\n')
audit = work / 'history.c'
audit.write_text(r"""
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <sys/resource.h>
extern size_t mi_usable_size(void*);
typedef struct { long faults, live, peak, allocations, frees; } Sample;
static Sample samples[256], current;
static int used;
static void report(void) {
    for (int i=0; i+1<used; i+=2) {
        Sample a=samples[i], b=samples[i+1];
        fprintf(stderr,"%ld %ld %ld %ld %ld\n", b.faults-a.faults, b.live,
                b.peak, b.allocations-a.allocations, b.frees-a.frees);
    }
}
void mark(void) {
    struct rusage usage;
    if (used==256 || getrusage(RUSAGE_SELF,&usage)) abort();
    if (!used) atexit(report);
    current.faults=usage.ru_minflt;
    samples[used++]=current;
}
static void *added(void *p) {
    if (p) {
        current.live+=mi_usable_size(p);
        current.allocations++;
        if (current.live>current.peak) current.peak=current.live;
    }
    return p;
}
void *count_malloc(size_t n) { return added(malloc(n)); }
void *count_calloc(size_t n,size_t w) { return added(calloc(n,w)); }
void *count_realloc(void *p,size_t n) {
    size_t prev=p?mi_usable_size(p):0;
    void *result=realloc(p,n);
    if (result || !n) current.live-=prev;
    return added(result);
}
void count_free(void *p) {
    if (p) { current.live-=mi_usable_size(p); current.frees++; }
    free(p);
}
""")
# A small parent avoids inheriting the Python interpreter's high-water mark.
parent = work / 'wait-child.c'
parent.write_text(r"""
#include <sys/wait.h>
#include <sys/resource.h>
#include <unistd.h>
#include <stdio.h>
#include <stdlib.h>
int main(int argc,char **argv) {
    if (argc!=2) return 1;
    pid_t child=fork();
    if (!child) {
        if (!freopen("/dev/null","w",stdout)) _Exit(2);
        execv(argv[1],argv+1);
        _Exit(3);
    }
    struct rusage usage;
    int status;
    if (child<0 || wait4(child,&status,0,&usage)<0 || status) return 4;
    printf("%ld\n",usage.ru_maxrss);
}
""")
report = {}
for name, prefix in [('before', before), ('after', after)]:
    sdk, = (prefix/'lib/clyth/releases').iterdir()
    cc = sdk/'libexec/zig-c.sh'
    allocator = sdk/'lib/allocator.o'
    exe = work/(name+'-instrumented')
    sp.run([cc,'-g0','-Wno-override-module',probe,audit,sdk/'lib/platform.o',
            sdk/'lib/standard.o',allocator,'-o',exe],check=True)
    sp.run([cc,'-g0',parent,'-o',work/'wait-child'],check=True)
    record = report[name] = dict(allocator=hashlib.sha256(allocator.read_bytes()).hexdigest(),
                                 phases={}, peakKiB=[])
    proc = sp.run([exe],capture_output=True,text=True,check=True)
    for line, sample in zip(proc.stdout.splitlines(),proc.stderr.splitlines(),strict=True):
        k,_,n,total = line.split()
        assert info['checks'][k] == [n,total]
        data = dict(zip(['minorFaults','liveBytes','peakBytes','allocations','frees'],
                        map(int,sample.split()),strict=True))
        record['phases'][k] = data
        if k in ('vector.growth','list.insert','list.copy','list.snapshot_iterate','record_list.copy','record_list.transfer'):
            print(name,k,data)
    assert record['phases']['vector.growth']['allocations'] == 1
    assert record['phases']['list.copy']['allocations'] == 16384
    assert record['phases']['record_list.transfer']['frees'] == 3*2048
    assert record['phases']['record_list.copy']['allocations'] == 3*2048
    assert record['phases']['record_list.transfer']['allocations'] == 0
for key, counts in report['before']['phases'].items():
    # Usable sizes include allocator rounding. A more compact allocation
    # is valid, but no phase may need more live bytes or more calls.
    for field in ['liveBytes', 'peakBytes']:
        assert report['after']['phases'][key][field] <= counts[field], (key,field)
    for field in ['allocations','frees']:
        assert counts[field] == report['after']['phases'][key][field], (key,field)
rng = random.Random(137)
for i in range(31):
    order = list(report)
    rng.shuffle(order)
    for name in order:
        report[name]['peakKiB'].append(int(sp.check_output([work/'wait-child',work/(name+'-workload')])))
for name, record in report.items():
    print(name,'peak RSS KiB (median, min, max)',statistics.median(record['peakKiB']),
          min(record['peakKiB']),max(record['peakKiB']))
(work/'history.json').write_text(json.dumps(report,indent=2)+'\n')
