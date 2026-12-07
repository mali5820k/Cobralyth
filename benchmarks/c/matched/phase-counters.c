// Diagnostic link only. Both native programs already bracket each phase with
// CLOCK_MONOTONIC. Take simultaneous, userspace-only Linux PMU snapshots
// there; keep clean throughput measurements in the uninstrumented binaries.
#include <linux/perf_event.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <sys/syscall.h>
#include <time.h>
#include <unistd.h>

enum { events=5 };
struct sample { uint64_t n, enabled, running, counts[events]; };
static struct sample begin;
static int group=-1, mark;

static void fatal(const char *s) { perror(s); _exit(77); }
static void open_counters(void) {
    const uint64_t configs[events]={
        PERF_COUNT_HW_INSTRUCTIONS, PERF_COUNT_HW_CPU_CYCLES, PERF_COUNT_HW_BRANCH_INSTRUCTIONS,
        PERF_COUNT_HW_BRANCH_MISSES, PERF_COUNT_HW_CACHE_MISSES
    };
    for (unsigned i=0;i<events;i++) {
        struct perf_event_attr a={.type=PERF_TYPE_HARDWARE,.size=sizeof(a),.config=configs[i],
            .exclude_kernel=1,.exclude_hv=1,.read_format=PERF_FORMAT_GROUP|
            PERF_FORMAT_TOTAL_TIME_ENABLED|PERF_FORMAT_TOTAL_TIME_RUNNING};
        int fd=(int)syscall(SYS_perf_event_open,&a,0,-1,group,0);
        if(fd<0) fatal("userspace perf_event_open");
        if(i==0) group=fd;
    }
}

int observed_clock_gettime(clockid_t clock,struct timespec *t) {
    int status=clock_gettime(clock,t);
    if(status || clock!=CLOCK_MONOTONIC) return status;
    if(group<0) open_counters();
    struct sample s;
    if(read(group,&s,sizeof s)!=(ssize_t)sizeof s || s.n!=events) fatal("read PMU group");
    if((mark++ & 1)==0) { begin=s; return status; }
    fprintf(stderr,"PMU %d %llu %llu",mark/2,
            (unsigned long long)(s.enabled-begin.enabled),(unsigned long long)(s.running-begin.running));
    for(unsigned i=0;i<events;i++)
        fprintf(stderr," %llu",(unsigned long long)(s.counts[i]-begin.counts[i]));
    fputc('\n',stderr);
    return status;
}
