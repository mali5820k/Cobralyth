// Supplemental algorithm-matched control. The pinned CC matrix retains its
// original constant-length, forward candidate-by-candidate implementation.
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>
#include "cc.h"

typedef str(char) text;
typedef struct { const unsigned char *data; size_t n; } span;

static span as_span(text *value) {
    return (span){(const unsigned char *)get(value,0), size(value)};
}

// Clang's portable native vectors map the 16 candidate columns to the
// target's byte comparisons (SSE2 on x86_64). The caller establishes that
// every lane fits, including those for the final needle character.
typedef unsigned char lanes16 __attribute__((ext_vector_type(16)));
typedef _Bool flags16 __attribute__((ext_vector_type(16)));
static flags16 matching_lanes(const unsigned char *p,unsigned char needle) {
    lanes16 lanes;
    memcpy(&lanes,p,sizeof lanes);
    return __builtin_convertvector(lanes==needle,flags16);
}

int64_t find_from(span source, span needle, int64_t start) {
    if (needle.n > source.n || (uint64_t)start > source.n-needle.n) return -1;
    if (!needle.n) return start;
    size_t end=source.n-needle.n+1, at=(size_t)start;
    if (needle.n<=4) {
        while (end-at>=16) {
            flags16 hits=matching_lanes(source.data+at,needle.data[0]);
            if (needle.n>=2) hits&=matching_lanes(source.data+at+1,needle.data[1]);
            if (needle.n>=3) hits&=matching_lanes(source.data+at+2,needle.data[2]);
            if (needle.n>=4) hits&=matching_lanes(source.data+at+3,needle.data[3]);
            uint16_t mask=__builtin_bit_cast(uint16_t,hits);
            if (mask) return (int64_t)(at+__builtin_ctz((unsigned)mask));
            at+=16;
        }
    }
    while (at<end) {
        const unsigned char *p=memchr(source.data+at,needle.data[0],end-at);
        if (!p) return -1;
        at=(size_t)(p-source.data);
        if (!memcmp(p,needle.data,needle.n)) return (int64_t)at;
        ++at;
    }
    return -1;
}

text remove_last(span source, span needle) {
    size_t head=source.n, tail=source.n;
    if (needle.n && needle.n<=source.n) {
        size_t i=source.n-needle.n;
        for (;;) {
            if (source.data[i]==needle.data[0] && !memcmp(source.data+i,needle.data,needle.n)) {
                head=i; tail=i+needle.n; break;
            }
            if (!i) break;
            --i;
        }
    }
    text out; init(&out);
    if (!reserve(&out,head+source.n-tail)) abort();
    if (head && !push_n(&out,(const char *)source.data,head)) abort();
    if (tail<source.n && !push_n(&out,(const char *)source.data+tail,source.n-tail)) abort();
    return out;
}

uint64_t sum_bytes(span source) {
    uint64_t sum=0;
    for (size_t i=0;i<source.n;++i) sum+=source.data[i];
    return sum;
}

static uint64_t now(void) {
    struct timespec t;
    if (clock_gettime(CLOCK_MONOTONIC,&t)) abort();
    return (uint64_t)t.tv_sec*1000000000+t.tv_nsec;
}

int main(void) {
    char alphabet[256]; for (int i=0;i<256;i++) alphabet[i]=(char)i;
    text source, needle, tails[256]; init(&source); init(&needle);
    for (int i=0;i<1024;i++) if (!push_n(&source,alphabet,16)) abort();
    if (!push_n(&needle,alphabet+13,3)) abort();
    for (int i=0;i<256;i++) {
        init(&tails[i]); if (!push_n(&tails[i],get(&source,i),64)) abort();
    }

    int64_t sum=0; uint64_t start=now();
    for (int i=0;i<16384;i++) sum+=find_from(as_span(&source),as_span(&needle),i);
    printf("string.find %llu 16384 %lld\n",(unsigned long long)(now()-start),(long long)sum);
    sum=0; start=now();
    for (int i=0;i<256;i++) {
        text value=remove_last(as_span(&tails[i]),as_span(&needle));
        if (size(&value)==61) sum+=(unsigned char)*get(&value,0);
        cleanup(&value);
    }
    printf("string.remove_last %llu 256 %lld\n",(unsigned long long)(now()-start),(long long)sum);
    for (int i=0;i<256;i++) cleanup(&tails[i]);
    cleanup(&needle); cleanup(&source);
    return 0;
}
