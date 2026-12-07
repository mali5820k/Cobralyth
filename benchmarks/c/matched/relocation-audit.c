// Conformance-only wrappers. The benchmark runs single-threaded. Clyth
// counted strings have a four-byte length followed by their payload.
#include <stdio.h>
#include <stddef.h>
extern void *__wrap_descriptor_malloc(size_t);
extern void *__wrap_descriptor_calloc(size_t,size_t);
static unsigned long count17, count37;
static void count(size_t n) {
    count17 += n == 17;
    count37 += n == 37;
}
void *count_malloc(size_t n) { count(n); return __wrap_descriptor_malloc(n); }
void *count_calloc(size_t n,size_t size) { count(n*size); return __wrap_descriptor_calloc(n,size); }
__attribute__((destructor)) static void report(void) {
    fprintf(stderr,"REQUESTS size17=%lu size37=%lu\n",count17,count37);
}
