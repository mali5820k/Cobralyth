// SPDX-FileCopyrightText: 2022 Muhammad H. Ali (mali5820k)
// SPDX-License-Identifier: MIT
// Diagnostic builds only. Track requested payload bytes without heap metadata.
// The harness renames allocator references in program objects, never libc.
#include <stdint.h>
#include <stddef.h>
#include <stdio.h>
#include <stdlib.h>
#include <unistd.h>
#include <string.h>
typedef union { max_align_t alignment; struct {size_t bytes; uint64_t magic;} item; } Header;
static const uint64_t magic=UINT64_C(0xa5f20e1738bca437);
static size_t attempts, live, bytes, peak, fail_at;
__attribute__((constructor)) static void read_failure(void) {
    const char *s=getenv("PROVIDER_FAIL_AT"); if(s) fail_at=strtoull(s,NULL,10);
}
void *provider_malloc(size_t n) {
    if(++attempts==fail_at || n>SIZE_MAX-sizeof(Header)) return NULL;
    Header *h=malloc(sizeof *h+n); if(!h) return NULL;
    h->item.bytes=n; h->item.magic=magic; live++; bytes+=n;
    if(bytes>peak) peak=bytes; return h+1;
}
void *provider_calloc(size_t n,size_t w) {
    if(w && n>SIZE_MAX/w) return NULL;
    void *p=provider_malloc(n*w); if(p) memset(p,0,n*w); return p;
}
void provider_free(void *p) {
    if(!p) return; Header *h=(Header *)p-1;
    if(h->item.magic!=magic || live==0 || bytes<h->item.bytes) _exit(90);
    h->item.magic=0; live--; bytes-=h->item.bytes; free(h);
}
void *provider_realloc(void *p,size_t n) {
    if(!p) return provider_malloc(n);
    if(!n) {provider_free(p);return NULL;}
    Header *h=(Header *)p-1;
    if(h->item.magic!=magic) _exit(90);
    if(++attempts==fail_at || n>SIZE_MAX-sizeof(Header)) return NULL;
    size_t old=h->item.bytes;
    h=realloc(h,sizeof *h+n); if(!h) return NULL;
    h->item.bytes=n; bytes=bytes-old+n;
    if(bytes>peak) peak=bytes; return h+1;
}
__attribute__((destructor)) static void report(void) {
    fprintf(stderr,"PROVIDER_ALLOC attempts=%zu peak=%zu live=%zu bytes=%zu\n",attempts,peak,live,bytes);
    if(bytes || live) _exit(91);
}
