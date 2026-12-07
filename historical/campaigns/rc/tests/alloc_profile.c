#define _GNU_SOURCE 1
#include <stdatomic.h>
#include <stdint.h>
#include <stdlib.h>
#include <stdio.h>
#include <time.h>
#include <malloc.h>
void *__real_malloc(size_t);void *__real_calloc(size_t,size_t);void *__real_realloc(void*,size_t);void __real_free(void*);
static atomic_llong live,live_bytes,total_alloc,total_bytes;
static _Thread_local int64_t local_alloc,local_bytes,started[9],a0[9],b0[9];
static atomic_llong ns[9],counts[9],allocs[9],bytes[9],histogram[9][17],copy_calls[9],copy_bytes[9];
static _Thread_local int active=-1,previous[9];
void *__real_memcpy(void*,const void*,size_t);void *__real_memmove(void*,const void*,size_t);
void *__wrap_memcpy(void*d,const void*s,size_t n){if(active>=0){atomic_fetch_add(&copy_calls[active],1);atomic_fetch_add(&copy_bytes[active],n);}return __real_memcpy(d,s,n);}
void *__wrap_memmove(void*d,const void*s,size_t n){if(active>=0){atomic_fetch_add(&copy_calls[active],1);atomic_fetch_add(&copy_bytes[active],n);}return __real_memmove(d,s,n);}

static int64_t now(void){struct timespec t;clock_gettime(CLOCK_THREAD_CPUTIME_ID,&t);return (int64_t)t.tv_sec*1000000000+t.tv_nsec;}
static void add(void*p,size_t requested){if(!p)return;atomic_fetch_add(&live,1);atomic_fetch_add(&live_bytes,malloc_usable_size(p));atomic_fetch_add(&total_alloc,1);atomic_fetch_add(&total_bytes,requested);local_alloc++;local_bytes+=requested;if(active>=0){int bin=0;size_t cap=8;while(requested>cap&&bin<16){cap*=2;bin++;}atomic_fetch_add(&histogram[active][bin],1);}}
static void sub(void*p){if(!p)return;atomic_fetch_sub(&live,1);atomic_fetch_sub(&live_bytes,malloc_usable_size(p));}
void *__wrap_malloc(size_t n){void*p=__real_malloc(n);add(p,n);return p;}
void *__wrap_calloc(size_t n,size_t s){void*p=__real_calloc(n,s);add(p,n*s);return p;}
void *__wrap_realloc(void*p,size_t n){size_t old=p?malloc_usable_size(p):0;void*q=__real_realloc(p,n);if(q||!n){if(p){atomic_fetch_sub(&live,1);atomic_fetch_sub(&live_bytes,old);}add(q,n);}return q;}
void __wrap_free(void*p){sub(p);__real_free(p);}
void rc_stage_begin(int32_t stage){previous[stage]=active;active=stage;started[stage]=now();a0[stage]=local_alloc;b0[stage]=local_bytes;}
void rc_stage_end(int32_t stage){atomic_fetch_add(&ns[stage],now()-started[stage]);atomic_fetch_add(&counts[stage],1);atomic_fetch_add(&allocs[stage],local_alloc-a0[stage]);atomic_fetch_add(&bytes[stage],local_bytes-b0[stage]);active=previous[stage];}
__attribute__((destructor)) static void report(void){for(int i=0;i<9;i++)fprintf(stderr,"RC_STAGE %d %lld %lld %lld %lld\n",i,(long long)counts[i],(long long)ns[i],(long long)allocs[i],(long long)bytes[i]);for(int i=0;i<9;i++){fprintf(stderr,"RC_MEMORY_CALLS %d %lld %lld\n",i,(long long)copy_calls[i],(long long)copy_bytes[i]);for(int b=0;b<17;b++)if(histogram[i][b])fprintf(stderr,"RC_ALLOC %d %lld %lld\n",i,(long long)(8ULL<<b),(long long)histogram[i][b]);}fprintf(stderr,"RC_HEAP %lld %lld %lld %lld\n",(long long)live,(long long)live_bytes,(long long)total_alloc,(long long)total_bytes);}
