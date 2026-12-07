// SPDX-FileCopyrightText: 2022 Muhammad H. Ali (mali5820k)
// SPDX-License-Identifier: MIT
#undef malloc
#undef calloc
#undef realloc
#undef free
/* Test-only test-renamed allocation counters; not a shipping allocator. */
#include <stdlib.h>
#include <stdint.h>
#include <stdio.h>
#include <malloc.h>
#include <stdatomic.h>
void *malloc(size_t);void *calloc(size_t,size_t);void *realloc(void*,size_t);void free(void*);
static atomic_llong test_heap_count,test_heap_bytes,test_heap_bins[1025];
static void account(void *p,int direction){if(!p)return;size_t n=malloc_usable_size(p);atomic_fetch_add(&test_heap_count,direction);atomic_fetch_add(&test_heap_bytes,(long long)n*direction);atomic_fetch_add(&test_heap_bins[n<1024?n:1024],direction);}
void *clyth_test_malloc(size_t n){void*p=malloc(n);account(p,1);return p;}
void *clyth_test_calloc(size_t n,size_t s){void*p=calloc(n,s);account(p,1);return p;}
void clyth_test_free(void*p){account(p,-1);free(p);}
void *clyth_test_realloc(void*p,size_t n){if(!p){void*q=realloc(p,n);account(q,1);return q;}size_t old=malloc_usable_size(p);void*q=realloc(p,n);if(q||!n){atomic_fetch_sub(&test_heap_count,1);atomic_fetch_sub(&test_heap_bytes,(long long)old);atomic_fetch_sub(&test_heap_bins[old<1024?old:1024],1);account(q,1);}return q;}
int64_t clyth_test_heap_stat(int32_t kind){return kind==0?atomic_load(&test_heap_count):kind==1?atomic_load(&test_heap_bytes):kind>=2&&kind<=1026?atomic_load(&test_heap_bins[kind-2]):0;}
__attribute__((destructor)) static void heap_report(void){fprintf(stderr,"HEAP_FINAL %lld %lld\n",atomic_load(&test_heap_count),atomic_load(&test_heap_bytes));for(int i=0;i<1025;i++){long long n=atomic_load(&test_heap_bins[i]);if(n)fprintf(stderr,"HEAP_BIN %d %lld\n",i,n);}}
