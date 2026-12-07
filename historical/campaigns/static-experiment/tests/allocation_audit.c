/* Test-only allocation interception. Never linked into the shipping module. */
#include <stdint.h>
#include <stddef.h>
#include <stdio.h>
#include <stdlib.h>
void *__real_malloc(size_t);void *__real_calloc(size_t,size_t);void *__real_realloc(void*,size_t);void __real_free(void*);
typedef struct {void *pointer;size_t size;void *caller;} Entry;
#define N (1u<<20)
static Entry entries[N];static size_t live,bytes,peak,allocs,frees;static int busy;
static size_t hash(void *p){return ((uintptr_t)p>>4)*11400714819323198485ull&(N-1);}
static void add(void *p,size_t n,void *caller){if(!p)return;size_t h=hash(p);while(entries[h].pointer&&entries[h].pointer!=(void*)1)h=(h+1)&(N-1);entries[h]=(Entry){p,n,caller};live++;bytes+=n;allocs++;if(bytes>peak)peak=bytes;}
static void del(void *p){if(!p)return;size_t h=hash(p);while(entries[h].pointer){if(entries[h].pointer==p){live--;bytes-=entries[h].size;frees++;entries[h].pointer=(void*)1;return;}h=(h+1)&(N-1);}}
void *__wrap_malloc(size_t n){void *p=__real_malloc(n);if(!busy)add(p,n,__builtin_return_address(0));return p;}
void *__wrap_calloc(size_t n,size_t z){void *p=__real_calloc(n,z);if(!busy)add(p,n*z,__builtin_return_address(0));return p;}
void *__wrap_realloc(void *p,size_t n){void *q=__real_realloc(p,n);if(!busy&&(q||!n)){del(p);add(q,n,__builtin_return_address(0));}return q;}
void __wrap_free(void *p){if(!busy)del(p);__real_free(p);}
__attribute__((destructor)) static void report(void){busy=1;fprintf(stderr,"ALLOC_AUDIT {\"allocations\":%zu,\"frees\":%zu,\"live\":%zu,\"bytes\":%zu,\"peakBytes\":%zu}\n",allocs,frees,live,bytes,peak);struct {void *caller;size_t count,bytes;} top[256]={0};size_t used=0;for(size_t i=0;i<N;i++)if(entries[i].pointer&&(uintptr_t)entries[i].pointer!=1){size_t j=0;while(j<used&&top[j].caller!=entries[i].caller)j++;if(j==used){if(used==256)continue;top[j].caller=entries[i].caller;used++;}top[j].count++;top[j].bytes+=entries[i].size;}for(size_t j=0;j<used;j++)if(top[j].count>1)fprintf(stderr,"ALLOC_SITE %p %zu %zu\n",top[j].caller,top[j].count,top[j].bytes);}
