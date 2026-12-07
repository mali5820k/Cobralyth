// Linked into the separate instrumentation run of the single-threaded workload.
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>

extern int32_t clyth_failed(void);
extern uint64_t clyth_nativeMonotonicNanos(void);
struct counts { uint64_t polls, allocations, reallocations, frees; };
static struct counts total, start;
static uint64_t live;
static unsigned clocks;

int32_t observe_failure(void) { ++total.polls; return clyth_failed(); }
void *observe_malloc(size_t bytes) {
    ++total.allocations; void *p=malloc(bytes); if (p) ++live; return p;
}
void *observe_calloc(size_t n,size_t bytes) {
    ++total.allocations; void *p=calloc(n,bytes); if (p) ++live; return p;
}
void *observe_realloc(void *old,size_t bytes) {
    int fresh=old==NULL; ++total.reallocations;
    void *p=realloc(old,bytes); if (p && fresh) ++live;
    return p;
}
void observe_free(void *p) {
    if (p) { ++total.frees; --live; }
    free(p);
}
uint64_t observe_clock(void) {
    if (clocks++ % 2 == 0) start=total;
    else fprintf(stderr,"POLL %llu %llu %llu %llu\n",
                 (unsigned long long)(total.polls-start.polls),
                 (unsigned long long)(total.allocations-start.allocations),
                 (unsigned long long)(total.reallocations-start.reallocations),
                 (unsigned long long)(total.frees-start.frees));
    return clyth_nativeMonotonicNanos();
}
__attribute__((destructor)) static void verify_heap(void) {
    fprintf(stderr,"HEAP live=%llu\n",(unsigned long long)live);
    if (live) abort();
}
