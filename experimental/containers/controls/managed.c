// SPDX-FileCopyrightText: 2022 Muhammad H. Ali (mali5820k)
// SPDX-License-Identifier: MIT
// Same seven phases and counted payload as benchmarks/c*/matched/record-large.
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>
#include <limits.h>
#include "rapidhash.h"
typedef struct {uint32_t length; unsigned char data[];} Text;
typedef struct {int64_t id; Text *text;} Row;
static Row duplicate(Row r) {
    size_t n=sizeof(Text)+r.text->length;
    Text *copy=malloc(n);
    if(!copy) abort();
    memcpy(copy,r.text,n);r.text=copy;return r;
}
static void drop(Row r){free(r.text);}
static size_t ihash(int64_t i){return rapidhash_withSeed(&i,sizeof i,0);}
static size_t rhash(Row r){return ihash(r.id);}
static int equal(Row a,Row b){
    if(a.id!=b.id)return 0;
    if(!a.text||!b.text)return a.text==b.text; /* OA calls EQUAL before OOR_EQUAL. */
    return a.text->length==b.text->length &&
        !memcmp(a.text->data,b.text->data,a.text->length);}
#ifdef USE_STC
#define T Keys,Row
#define i_keyclone duplicate
#define i_keydrop(p) drop(*(p))
#define i_hash(p) rhash(*(p))
#define i_eq(p,q) equal(*(p),*(q))
#include <stc/hashset.h>
#define T Table,int64_t,Row
#define i_valclone duplicate
#define i_valdrop(p) drop(*(p))
#define i_hash(p) ihash(*(p))
#include <stc/hashmap.h>
#define INIT Keys s={0},sc={0};Table m={0},mc={0}
#define RESERVE_S(n) Keys_reserve(&s,n)
#define ADD(x) Keys_insert(&s,duplicate(x))
#define SCLONE() sc=Keys_clone(s)
#define SHAS(k) Keys_contains(&sc,k)
#define SERASE(k) Keys_erase(&sc,k)
#define SSIZE(x) Keys_size(&x)
#define SDROP(x) Keys_drop(&x)
#define RESERVE_M(n) Table_reserve(&m,n)
#define PUT(k,r) Table_put(&m,k,duplicate(r))
#define MCLONE() mc=Table_clone(m)
#define GET(d,k) (&Table_get(&d,k)->second)
#define MSIZE(x) Table_size(&x)
#define MDROP(x) Table_drop(&x)
#else
#include "m-dict.h"
#define COPY(d,s) ((d)=duplicate(s))
#define REPLACE(d,s) do {Row fresh=duplicate(s);drop(d);(d)=fresh;}while(0)
#define ROPS M_OPEXTEND(M_POD_OPLIST,INIT_SET(COPY),SET(REPLACE),CLEAR(drop),EQUAL(equal),HASH(rhash))
#ifdef USE_OA
static int rsentinel(Row r,char n){return r.text==NULL && r.id==n;}
static Row rmake(char n){return (Row){n,NULL};}
static int isentinel(int64_t k,char n){return k==INT64_MIN+n;}
static int64_t imake(char n){return INT64_MIN+n;}
#define KOPS M_OPEXTEND(ROPS,OOR_EQUAL(rsentinel),OOR_SET(API_4(rmake)))
#define IOPS M_OPEXTEND(M_BASIC_OPLIST,HASH(ihash),OOR_EQUAL(isentinel),OOR_SET(API_4(imake)))
DICT_OASET_DEF(Keys,Row,KOPS)
DICT_OA_DEF2(Table,int64_t,IOPS,Row,ROPS)
#else
DICT_SET_DEF(Keys,Row,ROPS)
DICT_DEF2(Table,int64_t,M_OPEXTEND(M_BASIC_OPLIST,HASH(ihash)),Row,ROPS)
#endif
#define INIT Keys_t s,sc;Table_t m,mc;Keys_init(s);Table_init(m)
#define RESERVE_S(n) Keys_reserve(s,n)
#define ADD(x) Keys_push(s,x)
#define SCLONE() Keys_init_set(sc,s)
#define SHAS(k) (Keys_get(sc,k)!=NULL)
#define SERASE(k) Keys_erase(sc,k)
#define SSIZE(x) Keys_size(x)
#define SDROP(x) Keys_clear(x)
#define RESERVE_M(n) Table_reserve(m,n)
#define PUT(k,r) Table_set_at(m,k,r)
#define MCLONE() Table_init_set(mc,m)
#define GET(d,k) Table_get(d,k)
#define MSIZE(x) Table_size(x)
#define MDROP(x) Table_clear(x)
#endif
static uint64_t tick(void){struct timespec t;if(clock_gettime(CLOCK_MONOTONIC,&t))abort();return (uint64_t)t.tv_sec*1000000000+t.tv_nsec;}
static void report(const char *phase,uint64_t start,int n,int check){printf("%s %llu %d %d\n",phase,(unsigned long long)(tick()-start),n,check);fflush(stdout);}
int main(void) {
    int n=262144;
    Row k={0,malloc(sizeof(Text)+32)};
    if(!k.text)abort();
    k.text->length=32;memset(k.text->data,'r',32);k.text->data[12]=0;
    INIT;RESERVE_S(n);uint64_t t=tick();
    for(int i=0;i<n;i++){k.id=i;ADD(k);}report("insert",t,n,SSIZE(s));
    t=tick();SCLONE();report("copy",t,n,SSIZE(sc));
    int hits=0;t=tick();
    for(int i=0;i<2*n;i++){k.id=((uint32_t)i*40503)&(2*n-1);hits+=SHAS(k);}
    report("mixed",t,2*n,hits);k.id=0;k.text->data[13]='x';if(SHAS(k))abort();k.text->data[13]='r';
    int removed=0;t=tick();for(int i=0;i<n;i++){k.id=i;removed+=SERASE(k);}
    report("remove",t,n,removed);if(SSIZE(sc)||SSIZE(s)!=n)abort();SDROP(sc);SDROP(s);
    RESERVE_M(n);t=tick();for(int i=0;i<n;i++){k.id=i;PUT(k.id,k);}
    report("map_insert",t,n,MSIZE(m));t=tick();MCLONE();report("map_copy",t,n,MSIZE(mc));
    hits=0;t=tick();for(int i=0;i<n;i++){Row value=duplicate(*GET(mc,i));hits+=value.id==i&&value.text->data[12]==0;drop(value);}
    report("map_get_copy",t,n,hits);
    GET(mc,0)->text->data[0]='x';if(GET(m,0)->text->data[0]!='r')abort();
    MDROP(m);MDROP(mc);drop(k);return 0;
}
