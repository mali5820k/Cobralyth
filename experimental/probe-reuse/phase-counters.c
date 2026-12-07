// SPDX-FileCopyrightText: 2022 Muhammad H. Ali (mali5820k)
// SPDX-License-Identifier: MIT
// Diagnostic relinks only. Take one simultaneous userspace PMU snapshot at
// each existing application timer boundary and print after measurement.
#include <linux/perf_event.h>
#include <sys/syscall.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <unistd.h>
#include <errno.h>
#include <string.h>

struct counts { uint64_t count, enabled, running, events[5]; };
static struct counts snapshots[64];
static unsigned used;
static int leader = -1;
static void init(void) __attribute__((constructor));
static void init(void) {
    const int events[] = { PERF_COUNT_HW_INSTRUCTIONS, PERF_COUNT_HW_CPU_CYCLES,
        PERF_COUNT_HW_BRANCH_INSTRUCTIONS, PERF_COUNT_HW_BRANCH_MISSES, PERF_COUNT_HW_CACHE_MISSES };
    for(unsigned i=0;i<5;i++) {
        struct perf_event_attr a={0};
        a.size=PERF_ATTR_SIZE_VER0; a.type=PERF_TYPE_HARDWARE; a.config=events[i];
        a.exclude_kernel=1; a.exclude_hv=1;
        a.read_format=PERF_FORMAT_GROUP|PERF_FORMAT_TOTAL_TIME_ENABLED|PERF_FORMAT_TOTAL_TIME_RUNNING;
        const int fd=syscall(SYS_perf_event_open,&a,0,-1,leader,PERF_FLAG_FD_CLOEXEC);
        if(fd<0){fprintf(stderr,"PMU unavailable: %s\n",strerror(errno));exit(77);}
        if(i==0)leader=fd;
    }
}
#ifdef CXX_CLOCK
extern uint64_t __real__ZNSt6chrono3_V212steady_clock3nowEv(void);
#define ORIGINAL __real__ZNSt6chrono3_V212steady_clock3nowEv
#define MEASURE __wrap__ZNSt6chrono3_V212steady_clock3nowEv
#else
extern uint64_t clyth_nativeMonotonicNanos(void);
#define ORIGINAL clyth_nativeMonotonicNanos
#define MEASURE observe_timer
#endif
uint64_t MEASURE(void) {
    if(used>=64 || read(leader,&snapshots[used],sizeof(struct counts))!=sizeof(struct counts))_exit(78);
    used++;return ORIGINAL();
}
static void report(void) __attribute__((destructor));
static void report(void) {
    for(unsigned i=0;i<used;i++){
        const struct counts *c=snapshots+i;
        fprintf(stderr,"PMU %llu %llu",(unsigned long long)c->enabled,(unsigned long long)c->running);
        for(unsigned j=0;j<5;j++)fprintf(stderr," %llu",(unsigned long long)c->events[j]);
        fputc('\n',stderr);
    }
}
