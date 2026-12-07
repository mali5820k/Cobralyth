// SPDX-FileCopyrightText: 2022 Muhammad H. Ali (mali5820k)
// SPDX-License-Identifier: MIT
#include <stdint.h>
#include <inttypes.h>
#include <stdio.h>
#include <stdlib.h>
#include <time.h>
#include "rapidhash.h"
static size_t keyhash(int32_t k) { uint64_t bits=(uint32_t)k; return rapidhash_withSeed(&bits,sizeof bits,0); }
#if defined(USE_STC)
#define T Table,int,int
#define i_hash(p) keyhash(*(p))
#include <stc/hashmap.h>
#define T Keys,int
#define i_hash(p) keyhash(*(p))
#include <stc/hashset.h>
#define SETUP Table m={0}; Keys s={0}
#define PUT(k,v) Table_put(&m,k,v)
#define GET(k) Table_at(&m,k)
#define HAS(k) Table_contains(&m,k)
#define ERASE(k) Table_erase(&m,k)
#define ADD(k) (Keys_insert(&s,k).inserted)
#define MEMBER(k) Keys_contains(&s,k)
#define REMOVE(k) Keys_erase(&s,k)
#define DROP() do {Table_drop(&m); Keys_drop(&s);} while(0)
#elif defined(USE_CC)
#include <cc.h>
#define CC_HASH int, { return keyhash(val); }
#include <cc.h>
#define SETUP map(int,int) m; set(int) s; init(&m); init(&s)
#define PUT(k,v) insert(&m,k,v)
#define GET(k) get(&m,k)
#define HAS(k) (get(&m,k)!=NULL)
#define ERASE(k) erase(&m,k)
#define ADD(k) (insert(&s,k)!=NULL)
#define MEMBER(k) (get(&s,k)!=NULL)
#define REMOVE(k) erase(&s,k)
#define DROP() do {cleanup(&m); cleanup(&s);} while(0)
#else
#include "m-dict.h"
#ifdef USE_OA
static bool sentinel(int k,char n) {return k==INT_MIN+n;}
static int reserved_key(char n) {return INT_MIN+n;}
#define OPS M_OPEXTEND(M_BASIC_OPLIST,HASH(keyhash),OOR_EQUAL(sentinel),OOR_SET(API_4(reserved_key)))
DICT_OA_DEF2(Table,int,OPS,int,M_BASIC_OPLIST)
DICT_OASET_DEF(Keys,int,OPS)
#else
#define OPS M_OPEXTEND(M_BASIC_OPLIST,HASH(keyhash))
DICT_DEF2(Table,int,OPS,int,M_BASIC_OPLIST)
DICT_SET_DEF(Keys,int,OPS)
#endif
#define SETUP Table_t m; Keys_t s; Table_init(m); Keys_init(s)
#define PUT(k,v) Table_set_at(m,k,v)
#define GET(k) Table_get(m,k)
#define HAS(k) (Table_get(m,k)!=NULL)
#define ERASE(k) Table_erase(m,k)
#define ADD(k) (Keys_push(s,k),1)
#define MEMBER(k) (Keys_get(s,k)!=NULL)
#define REMOVE(k) Keys_erase(s,k)
#define DROP() do {Table_clear(m); Keys_clear(s);} while(0)
#endif
static uint64_t tick(void) {struct timespec t; if(clock_gettime(CLOCK_MONOTONIC,&t)) abort(); return (uint64_t)t.tv_sec*1000000000+t.tv_nsec;}
static int key(int i,int n) {return (int)(((unsigned)i*40503+73)&(unsigned)(n-1));}
int main(void) {
    FILE *f=fopen("table.bin","rb"); if(!f) return 1;
    int op=fgetc(f), n=fgetc(f)?65536:1024; fclose(f);
    SETUP;
    if(op!=1 && op!=6) for(int i=0;i<n;i++) {int k=key(i,n); if(op<6) {PUT(k,i+1);} else {(void)ADD(k);}}
    uint64_t sum=0, t=tick();
    for(int i=0;i<n;i++) {
        int k=key(i,n);
        if(op<=2) {PUT(k,i+2);}
        else if(op==3) sum+=*GET(k);
        else if(op==4) sum+=HAS(k+n);
        else if(op==5) sum+=ERASE(k);
        else if(op==6) sum+=ADD(k);
        else if(op==7) sum+=MEMBER(k);
        else sum+=REMOVE(k);
    }
    uint64_t ns=tick()-t;
    if(op<=2) for(int i=0;i<n;i++) sum+=*GET(key(i,n));
    if(op==6 || op==8) for(int i=0;i<n;i++) {
        if ((MEMBER(key(i,n))!=0)!=(op==6)) return 4;
    }
    DROP();
    printf("%" PRIu64 " %d %" PRIu64 "\n",ns,n,sum);
}
