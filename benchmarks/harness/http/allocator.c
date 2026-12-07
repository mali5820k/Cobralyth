// SPDX-FileCopyrightText: 2022 Muhammad H. Ali (mali5820k)
// SPDX-License-Identifier: MIT
// Diagnostic only. Application binaries in the timing portfolio do not link this observer.
#include <fcntl.h>
#include <stdint.h>
#include <stdatomic.h>
#include <stdlib.h>
#include <sys/mman.h>
#include <time.h>
#include <unistd.h>
static _Atomic uint64_t *counts;
static uint64_t now(void) {
    struct timespec ts; clock_gettime(CLOCK_MONOTONIC,&ts);
    return (uint64_t)ts.tv_sec*1000000000+ts.tv_nsec;
}
__attribute__((constructor)) static void init(void) {
    const char *p=getenv("BENCH_ALLOC_PAGE");
    if (!p) return;
    int fd=open(p,O_RDWR|O_CREAT|O_TRUNC,0600);
    if(fd<0 || ftruncate(fd,4096)!=0)_exit(125);
    void *m=mmap(0,4096,PROT_READ|PROT_WRITE,MAP_SHARED,fd,0);
    close(fd); if(m==MAP_FAILED)_exit(125); counts=m;
}
static void observe(int op,size_t bytes,uint64_t start) {
    if(!counts)return;
    uint64_t elapsed=now()-start;
    atomic_fetch_add_explicit(counts+op,1,memory_order_relaxed);
    atomic_fetch_add_explicit(counts+4+op,bytes,memory_order_relaxed);
    atomic_fetch_add_explicit(counts+8+op,elapsed,memory_order_relaxed);
}
#ifdef BENCH_GLIBC_INTERPOSE
extern void *__libc_malloc(size_t), *__libc_calloc(size_t,size_t), *__libc_realloc(void*,size_t);
extern void __libc_free(void*);
#define FRONT(x) x
#define BACK(x) __libc_##x
#else
#define FRONT(x) bench_##x
#define BACK(x) x
#endif
void *FRONT(malloc)(size_t n){uint64_t s=now();void *p=BACK(malloc)(n);observe(0,n,s);return p;}
void *FRONT(calloc)(size_t n,size_t w){uint64_t s=now();void *p=BACK(calloc)(n,w);observe(1,n*w,s);return p;}
void *FRONT(realloc)(void *v,size_t n){uint64_t s=now();void *p=BACK(realloc)(v,n);observe(2,n,s);return p;}
void FRONT(free)(void *p){uint64_t s=now();BACK(free)(p);observe(3,0,s);}
