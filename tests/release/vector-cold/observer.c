// SPDX-FileCopyrightText: 2026 Muhammad H. Ali
// SPDX-License-Identifier: MIT
// Linux diagnostic only. Counters and logging are outside the production executable.
#include <fcntl.h>
#include <string.h>
#include <unistd.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <sys/resource.h>
#include <time.h>

struct event {
    size_t bytes;
    uint64_t ns;
    long minor, major;
    int moved;
};
struct interval {
    struct event events[32];
    unsigned calls;
    long minor, major;
    uint64_t ns;
};
static struct interval trace[64];
static struct rusage before;
static uint64_t start;
static int active, iteration;
static unsigned pre_allocations;
static long thp_before=-1, thp_after=-1;
static long huge_kib(void) {
    char buf[4096];
    int fd=open("/proc/self/smaps_rollup",O_RDONLY); if(fd<0) return -1;
    ssize_t n=read(fd,buf,sizeof(buf)-1);close(fd);if(n<=0)return -1;
    buf[n]=0;char *p=strstr(buf,"AnonHugePages:");return p?strtol(p+14,NULL,10):-1;
}
static uint64_t ns(void) {
    struct timespec t;
    if (clock_gettime(CLOCK_MONOTONIC,&t)) abort();
    return (uint64_t)t.tv_sec*1000000000+t.tv_nsec;
}
static int measure(void) { return active && iteration<64; }
uint64_t observe_timer(void) {
    if (!active) {
        if(!iteration)thp_before=huge_kib();
        getrusage(RUSAGE_SELF,&before);
        active=1; start=ns();
        return start;
    }
    uint64_t end=ns();
    active=0;
    if (iteration<64) {
        struct rusage after;
        getrusage(RUSAGE_SELF,&after);
        trace[iteration].ns=end-start;
        trace[iteration].minor=after.ru_minflt-before.ru_minflt;
        trace[iteration].major=after.ru_majflt-before.ru_majflt;
    }
    if(!iteration)thp_after=huge_kib();
    ++iteration;
    return end;
}
void *observe_realloc(void *old,size_t n) {
    if (!measure()) {
        if (!iteration) ++pre_allocations;
        return realloc(old,n);
    }
    struct interval *in=&trace[iteration];
    if(in->calls>=32) abort();
    struct event *e=&in->events[in->calls++];
    struct rusage a,b;
    getrusage(RUSAGE_SELF,&a);
    uint64_t t=ns();
    uintptr_t prev=(uintptr_t)old;
    void *p=realloc(old,n);
    e->ns=ns()-t;
    getrusage(RUSAGE_SELF,&b);
    e->bytes=n;e->minor=b.ru_minflt-a.ru_minflt;e->major=b.ru_majflt-a.ru_majflt;
    e->moved=prev!=(uintptr_t)p;
    return p;
}
void *observe_malloc(size_t n) { if(!active&&!iteration) ++pre_allocations; return malloc(n); }
void *observe_calloc(size_t n,size_t w) { if(!active&&!iteration) ++pre_allocations; return calloc(n,w); }
__attribute__((destructor)) static void dump(void) {
    fprintf(stderr,"anon_huge_kib %ld %ld\n",thp_before,thp_after);
    fprintf(stderr,"pre_allocations %u\n",pre_allocations);
    for(int i=0;i<iteration && i<64;++i) {
        struct interval *r=&trace[i];
        fprintf(stderr,"sample %d %llu %ld %ld %u\n",i,(unsigned long long)r->ns,r->minor,r->major,r->calls);
        for(unsigned j=0;j<r->calls;++j) {
            struct event *e=&r->events[j];
            fprintf(stderr,"grow %d %zu %llu %ld %ld %d\n",i,e->bytes,(unsigned long long)e->ns,e->minor,e->major,e->moved);
        }
    }
}
