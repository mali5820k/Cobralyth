#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <time.h>
#include "rapidhash.h"
#include "cc.h"
#define CC_HASH int64_t, {return rapidhash_withSeed(&val, sizeof val, 0);}
#include "cc.h"
#define CC_LOAD int64_t, 0.75
#include "cc.h"

typedef map(int64_t,int64_t) mapping;
typedef set(int64_t) membership;
static int64_t map_reads(mapping *values,int offset,int salt) {
    int64_t total=0;
    for (int i=0;i<16384;i++) {
        int64_t k=((i*40503+salt)&16383)+offset;
        int64_t *v=get(values,k);
        total+=v?*v:0;
    }
    return total;
}
static int64_t set_reads(membership *keys,int offset,int salt) {
    int64_t total=0;
    for (int i=0;i<16384;i++) {
        int64_t k=((i*40503+salt)&16383)+offset;
        total+=get(keys,k)!=NULL;
    }
    return total;
}
static uint64_t now(void) {
    struct timespec t;
    if (clock_gettime(CLOCK_MONOTONIC,&t)) abort();
    return t.tv_sec*UINT64_C(1000000000)+t.tv_nsec;
}
int main(void) {
    mapping values; init(&values); membership keys; init(&keys);
    for (int i=0;i<16384;i++) {
        int64_t k=(i*40503)&16383;
        if (!insert(&values,k,k+1) || !insert(&keys,k)) abort();
    }
    const char *names[]={"hit","half","miss"};
    for (int phase=0;phase<3;phase++) {
        int offset=phase*8192;
        uint64_t start=now(); int64_t total=0;
        for (int r=0;r<32;r++) total+=map_reads(&values,offset,17*r);
        printf("map.%s %llu 524288 %lld\n",names[phase],(unsigned long long)(now()-start),(long long)total);
        start=now(); total=0;
        for (int r=0;r<32;r++) total+=set_reads(&keys,offset,17*r);
        printf("set.%s %llu 524288 %lld\n",names[phase],(unsigned long long)(now()-start),(long long)total);
    }
    cleanup(&keys); cleanup(&values);
}
