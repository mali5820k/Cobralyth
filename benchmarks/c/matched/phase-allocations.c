// Collection workloads are single-threaded. Count calls issued by the linked
// benchmark and Clyth runtime objects only during their measured operation.
#include <inttypes.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>

static int active;
static unsigned phase;
static struct {
    uint64_t malloc_calls, calloc_calls, realloc_calls, free_calls, bytes;
} counts;

void *observed_malloc(size_t n) {
    if (active) { ++counts.malloc_calls; counts.bytes += n; }
    return malloc(n);
}
void *observed_calloc(size_t n, size_t size) {
    if (active) { ++counts.calloc_calls; counts.bytes += (uint64_t)n * size; }
    return calloc(n,size);
}
void *observed_realloc(void *previous, size_t size) {
    if (active) { ++counts.realloc_calls; counts.bytes += size; }
    return realloc(previous,size);
}
void observed_free(void *p) {
    if (active) ++counts.free_calls;
    free(p);
}
int observed_clock_gettime(clockid_t id, struct timespec *result) {
    int status = clock_gettime(id,result);
    if (status) return status;
    if (active) {
        active = 0;
        fprintf(stderr, "ALLOC %u %" PRIu64 " %" PRIu64 " %" PRIu64 " %" PRIu64 " %" PRIu64 "\n",
                ++phase, counts.malloc_calls, counts.calloc_calls, counts.realloc_calls,
                counts.free_calls, counts.bytes);
    } else {
        memset(&counts,0,sizeof counts);
        active = 1;
    }
    return 0;
}
