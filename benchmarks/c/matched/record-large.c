// Compare inline and separately allocated CC keys using the same payload,
// CC topology, RapidHash, independent copies and key-based erase.
#include <stdint.h>
#include <stdlib.h>
#include <stdio.h>
#include <string.h>
#include <time.h>
#include "cc.h"
#include "rapidhash.h"

typedef struct { uint32_t length; unsigned char bytes[]; } text;
typedef struct { int64_t id; text *payload; } row;
#if INLINE_KEYS
typedef row key_type;
#define AS_ROW(k) (&(k))
#define QUERY(r) (r)
#else
typedef row *key_type;
#define AS_ROW(k) (k)
#define QUERY(r) (&(r))
#endif

#define CC_HASH key_type, { return rapidhash_withSeed(&AS_ROW(val)->id, sizeof(int64_t), 0); }
#include "cc.h"
#define CC_CMPR key_type, { \
    const row *a = AS_ROW(val_1), *b = AS_ROW(val_2); \
    if (a->id != b->id) return a->id > b->id ? 1 : -1; \
    if (a->payload->length != b->payload->length) return a->payload->length > b->payload->length ? 1 : -1; \
    return memcmp(a->payload->bytes, b->payload->bytes, a->payload->length); }
#include "cc.h"
#define CC_DTOR key_type, { free(AS_ROW(val)->payload); if (!INLINE_KEYS) free(AS_ROW(val)); }
#include "cc.h"
#define CC_LOAD key_type, 0.75
#include "cc.h"

#define CC_HASH int64_t, { return rapidhash_withSeed(&val, sizeof val, 0); }
#include "cc.h"
#define CC_LOAD int64_t, 0.75
#include "cc.h"
static key_type duplicate(row source) {
    size_t n = sizeof(text) + source.payload->length;
    text *copy = malloc(n);
    if (!copy) abort();
    memcpy(copy, source.payload, n);
    source.payload = copy;
#if INLINE_KEYS
    return source;
#else
    row *box = malloc(sizeof *box);
    if (!box) abort();
    *box = source;
    return box;
#endif
}
static uint64_t now(void) {
    struct timespec ts;
    if (clock_gettime(CLOCK_MONOTONIC, &ts)) abort();
    return (uint64_t)ts.tv_sec * 1000000000 + ts.tv_nsec;
}
static void sample(const char *name, uint64_t start, int n, int result) {
    uint64_t elapsed = now() - start;
    printf("%s %llu %d %d\n", name, (unsigned long long)elapsed, n, result);
}
static void measure(int n) {
    row key = {0, malloc(sizeof(text) + 32)};
    if (!key.payload) abort();
    key.payload->length = 32;
    memset(key.payload->bytes, 'r', 32);
    key.payload->bytes[12] = 0;
    set(key_type) original, copy;
    init(&original);
    if (!reserve(&original, n)) abort();
    uint64_t t = now();
    for (int i=0; i<n; ++i) {
        key.id = i;
        if (!insert(&original, duplicate(key))) abort();
    }
    sample("insert", t, n, size(&original));
    t = now();
    if (!init_clone(&copy, &original)) abort();
    for_each(&copy, elem) *elem = duplicate(*AS_ROW(*elem));
    sample("copy", t, n, size(&copy));
    int hits = 0; t = now();
    for (int i=0; i<n*2; ++i) {
        key.id = (int64_t)(((uint32_t)i * UINT32_C(40503)) & (uint32_t)(2*n-1));
        hits += get(&copy, QUERY(key)) != NULL;
    }
    sample("mixed", t, 2*n, hits);
    key.id=0;
    if (!get(&copy, QUERY(key))) abort();
    key.payload->bytes[13] = 'x';
    if (get(&copy, QUERY(key))) abort();
    key.payload->bytes[13] = 'r';
    int removed=0; t=now();
    for (int i=0; i<n; ++i) {
        key.id = i;
        removed += erase(&copy, QUERY(key)) != 0;
    }
    sample("remove", t, n, removed);
    if (size(&copy) || size(&original) != (size_t)n || !get(&original, QUERY(key))) abort();
    cleanup(&copy); cleanup(&original);
    map(int64_t,key_type) table, cloned;
    init(&table);
    if (!reserve(&table,n)) abort();
    t=now();
    for (int i=0; i<n; ++i) {
        key.id=i;
        if (!insert(&table,(int64_t)i,duplicate(key))) abort();
    }
    sample("map_insert",t,n,size(&table));
    t=now();
    if (!init_clone(&cloned,&table)) abort();
    for_each(&cloned, elem) *elem=duplicate(*AS_ROW(*elem));
    sample("map_copy",t,n,size(&cloned));
    hits=0; t=now();
    for (int i=0; i<n; ++i) {
        key_type *entry=get(&cloned,(int64_t)i);
        if (!entry) abort();
        key_type copy=duplicate(*AS_ROW(*entry));
        row *value=AS_ROW(copy);
        hits+=value->id==i && value->payload->bytes[12]==0;
        free(value->payload);
#if !INLINE_KEYS
        free(value);
#endif
    }
    sample("map_get_copy",t,n,hits);
    AS_ROW(*get(&cloned,(int64_t)0))->payload->bytes[0]='x';
    if (AS_ROW(*get(&table,(int64_t)0))->payload->bytes[0]!='r') abort();
    cleanup(&cloned); cleanup(&table); free(key.payload);

}
int main(void) { measure(262144); return 0; }
