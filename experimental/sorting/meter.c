// SPDX-FileCopyrightText: 2022 Muhammad H. Ali (mali5820k)
// SPDX-License-Identifier: MIT
// Diagnostic-only allocation accounting for single-threaded sorting kernels.
// Native controls route static object references through the linker; Clyth
// objects are instrumented before linking to the SDK's original allocator.
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#ifdef KITE
#define REAL(name) name
#define METER(name) measured_##name
#else
#define REAL(name) __real_##name
#define METER(name) __wrap_##name
extern void *__real_malloc(size_t), *__real_calloc(size_t,size_t), *__real_realloc(void*,size_t);
extern void __real_free(void*);
#endif
static int active;
static size_t calls,peak,live;
static struct {void *p; size_t n;} slots[256];
void audit_start(void) {
    if(active || live) abort();
    calls=peak=0;active=1;
}
void audit_finish(void) {
    active=0;
    fprintf(stderr,"METER %zu %zu %zu\n",calls,peak,live);
    if(live)abort();
}
static void acquire(void *p,size_t n) {
    if(!active || !p)return;
    for(size_t i=0;i<256;i++) if(!slots[i].p) {
        slots[i].p=p;slots[i].n=n;calls++;live+=n;if(live>peak)peak=live;return;
    }
    abort();
}
static void release(uintptr_t p) {
    if(!p || !active)return;
    for(size_t i=0;i<256;i++) if((uintptr_t)slots[i].p==p){ live-=slots[i].n;slots[i].p=NULL;return; }
    abort(); // Free of an input owner would invalidate this measurement boundary.
}
void *METER(malloc)(size_t n) {void *p=REAL(malloc)(n);acquire(p,n);return p;}
void *METER(calloc)(size_t n,size_t w){void *p=REAL(calloc)(n,w);acquire(p,n*w);return p;}
void *METER(realloc)(void *p,size_t n){
    uintptr_t old=(uintptr_t)p;
    void *q=REAL(realloc)(p,n);
    if(q || !n){release(old);acquire(q,n);}
    return q;
}
void METER(free)(void *p){release((uintptr_t)p);REAL(free)(p);}
#ifdef KITE
extern uint64_t clyth_nativeMonotonicNanos(void);
uint64_t measured_clock(void) {
    if(active)audit_finish();else audit_start();
    return clyth_nativeMonotonicNanos();
}
#endif
