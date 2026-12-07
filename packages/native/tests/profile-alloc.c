// SPDX-FileCopyrightText: 2022 Muhammad H. Ali (mali5820k)
// SPDX-License-Identifier: MIT
// Diagnostic-only relink. The interposed application objects alone call these
// wrappers; libc, the interceptor and symbolization do not count themselves.
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <stdatomic.h>
#include <inttypes.h>
struct entry { uintptr_t address; uint64_t counts[5]; };
static struct entry sites[8192];
static uint64_t totals[5];
static long live;
extern int32_t clyth_failed(void);
// The plaintext lane has one server thread. No worker or signal handler
// calls an allocator. Keep this diagnostic out of clean timing trials.
static void record(uintptr_t pc,unsigned op) {
    unsigned i=(unsigned)(pc ^ (pc>>10)) & 8191u;
    while (sites[i].address && sites[i].address!=pc) i=(i+1)&8191u;
    sites[i].address=pc; ++sites[i].counts[op]; ++totals[op];
}
#define EVENT(n) record((uintptr_t)__builtin_return_address(0),(n))
void *audit_malloc(size_t n) { EVENT(0); void *p=malloc(n); if(p) ++live; return p; }
void *audit_calloc(size_t n,size_t s) { EVENT(1); void *p=calloc(n,s); if(p) ++live; return p; }
void *audit_realloc(void *p,size_t n) { EVENT(2); int fresh=p==NULL; void *q=realloc(p,n); if(q && fresh) ++live; return q; }
void audit_free(void *p) { EVENT(3); if(p) --live; free(p); }
int32_t audit_failed(void) { EVENT(4); return clyth_failed(); }
__attribute__((destructor)) static void report(void) {
    for(unsigned i=0;i<8192;i++) if(sites[i].address) {
        fprintf(stderr,"SITE %" PRIxPTR,sites[i].address);
        for(unsigned j=0;j<5;j++) fprintf(stderr," %" PRIu64,sites[i].counts[j]);
        fputc('\n',stderr);
    }
    fprintf(stderr,"HEAP live=%ld",live);
    for(unsigned i=0;i<5;i++) fprintf(stderr," %" PRIu64,totals[i]);
    fputc('\n',stderr);
    if(live) _Exit(91);
}
