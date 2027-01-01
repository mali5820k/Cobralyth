// SPDX-FileCopyrightText: 2026 Muhammad H. Ali
// SPDX-License-Identifier: MIT
#define _GNU_SOURCE
#include <inttypes.h>
#include <pthread.h>
#include <sched.h>
#include <stdatomic.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>

#ifdef CLYTH_POSITION_OWNED
extern int64_t position_sample(int32_t, int32_t) __asm__("f.positionBatch");
#else
extern int64_t position_sample(int32_t, int32_t, void *) __asm__("f.positionBatch");
extern int32_t *positionArenaPrepare(int32_t estimate);
extern void positionArenaReset(int32_t *owner);
extern size_t positionArenaHeaderBytes(void);
extern void releaseDMARegion(int32_t *owner);
#endif

#ifdef CLYTH_POSITION_AUDIT
typedef struct { void **data; int32_t size, capacity; } Directory;
extern void d_push(Directory *directory, void *item);
static size_t objects, object_frees, directory_changes, directory_bytes, directory_peak;
static size_t blocks, capacity, requested, placed, peak_unused, peak_bytes;

static void measure_capacity(void) {
    size_t unused = capacity - placed;
    if (unused > peak_unused) peak_unused = unused;
#ifdef CLYTH_POSITION_OWNED
    size_t payload = (objects - object_frees) * 8;
#else
    size_t payload = requested + positionArenaHeaderBytes();
#endif
    size_t bytes = payload + directory_bytes;
    if (bytes > peak_bytes) peak_bytes = bytes;
}

void positionBlockAcquired(size_t available, size_t bytes) {
    if (bytes < available) abort();
    blocks++;
    capacity += available;
    requested += bytes;
    measure_capacity();
}

void positionArenaObjectPlaced(size_t bytes) {
    placed += bytes;
    if (placed > capacity) abort();
}

void *positionHeapAlloc(size_t bytes) {
    if (bytes != 8) abort();
    void *object = malloc(bytes);
    if (object) {
        objects++;
        measure_capacity();
    }
    return object;
}

void positionHeapFree(void *object) {
    if (!object || object_frees >= objects) abort();
    object_frees++;
    free(object);
}

void positionAuditPush(Directory *directory, void *object) {
    int32_t old_capacity = directory->capacity;
    d_push(directory, object);
    if (directory->capacity != old_capacity) {
        directory_changes++;
        directory_bytes = (size_t)directory->capacity * sizeof(*directory->data);
        if (directory_bytes > directory_peak) directory_peak = directory_bytes;
        measure_capacity();
    }
}

void positionAuditDirectoryFree(void *data) {
    if (!data || !directory_bytes) abort();
    directory_bytes = 0;
    free(data);
}
#endif

static uint64_t now(void) {
    struct timespec stamp;
    if (clock_gettime(CLOCK_MONOTONIC_RAW, &stamp)) abort();
    return (uint64_t)stamp.tv_sec * UINT64_C(1000000000) + (uint64_t)stamp.tv_nsec;
}

static int setting(const char *name, int limit) {
    const char *value = getenv(name);
    if (!value || !*value) abort();
    char *end;
    long result = strtol(value, &end, 10);
    if (*end || result < 0 || result > limit) abort();
    return (int)result;
}

#if !defined(CLYTH_POSITION_OWNED) && !defined(CLYTH_POSITION_AUDIT)
typedef struct {
    _Atomic(int32_t *) ready;
    int cpu, estimate, rounds;
} Lookahead;

static void *prepare_next(void *context) {
    Lookahead *mailbox = context;
    cpu_set_t cpus;
    CPU_ZERO(&cpus);
    CPU_SET(mailbox->cpu, &cpus);
    if (pthread_setaffinity_np(pthread_self(), sizeof(cpus), &cpus)) abort();
    for (int i = 0; i < mailbox->rounds; i++) {
        while (atomic_load_explicit(&mailbox->ready, memory_order_acquire)) {
            atomic_signal_fence(memory_order_acquire);
        }
        int32_t *arena = positionArenaPrepare(mailbox->estimate);
        if (!arena) abort();
        atomic_store_explicit(&mailbox->ready, arena, memory_order_release);
    }
    return NULL;
}

static int32_t *take_next(Lookahead *mailbox) {
    int32_t *arena;
    while (!(arena = atomic_load_explicit(&mailbox->ready, memory_order_acquire))) {
        atomic_signal_fence(memory_order_acquire);
    }
    atomic_store_explicit(&mailbox->ready, NULL, memory_order_release);
    return arena;
}
#endif

// Unlike ru_maxrss, this reflects this exec image on Linux.
static long peak_rss(void) {
    FILE *status = fopen("/proc/self/status", "r");
    if (!status) return -1;
    char line[128];
    long peak = -1;
    while (fgets(line, sizeof(line), status)) {
        if (sscanf(line, "VmHWM: %ld kB", &peak) == 1) break;
    }
    fclose(status);
    return peak;
}

static int64_t batch(int count, int seed, int32_t *arena) {
#ifdef CLYTH_POSITION_OWNED
    (void)arena;
    int64_t result = position_sample(count, seed);
#else
    int64_t result = position_sample(count, seed, arena);
#endif
    int64_t expected = INT64_C(13) * count * (count - 1) / 2 - INT64_C(2) * count * seed;
    if (result != expected) abort();
    return result;
}

static int compare_latency(const void *left, const void *right) {
    uint64_t a = *(const uint64_t *)left, b = *(const uint64_t *)right;
    return (a > b) - (a < b);
}

int32_t positionBenchRun(void) {
    int count = setting("POSITION_COUNT", 1048576);
    int rounds = setting("POSITION_ROUNDS", 1000000);
    int estimate = setting("POSITION_ESTIMATE", 2097152);
    int reuse = setting("POSITION_REUSE", 1);
    int latency = setting("POSITION_LATENCY", 1);
    int peer = setting("POSITION_PEER", CPU_SETSIZE) - 1;
#if !defined(CLYTH_POSITION_OWNED) && !defined(CLYTH_POSITION_AUDIT)
    Lookahead mailbox = {.cpu = peer, .estimate = estimate, .rounds = rounds};
    pthread_t worker;
#else
    if (peer >= 0) abort();
#endif
    if (peer >= 0 && (!estimate || estimate < count || reuse)) abort();
    if (rounds < 1 || (reuse && (!estimate || estimate < count))) abort();
#ifndef CLYTH_POSITION_AUDIT
    uint64_t *times = latency ? malloc((size_t)rounds * sizeof(*times)) : NULL;
    if (latency && !times) abort();
    int warmup = rounds < 200 ? 0 : 200;
#else
    if (rounds != 1 || latency || reuse) abort();
    int warmup = 0;
    uint64_t *times = NULL;
#endif
    int32_t *arena = NULL;
    int64_t checksum = 0;
    uint64_t prep = 0;
    uint64_t total_start = now();
    for (int i = -warmup; i < rounds; i++) {
        if (!i) total_start = now();
        uint64_t start = latency ? now() : 0;
#if !defined(CLYTH_POSITION_OWNED) && !defined(CLYTH_POSITION_AUDIT)
        if (!i && peer >= 0 && pthread_create(&worker, NULL, prepare_next, &mailbox)) abort();
        if (peer >= 0 && i >= 0) {
            arena = take_next(&mailbox);
        } else
#endif
#ifndef CLYTH_POSITION_OWNED
        if (!reuse || !arena) {
            arena = positionArenaPrepare(estimate);
            if (!arena) abort();
        } else {
            positionArenaReset(arena);
        }
#else
        (void)estimate;
#endif
        if (latency && i >= 0) prep += now() - start;
        int seed = (i + warmup) % 31;
        int64_t result = batch(count, seed, arena);
#ifndef CLYTH_POSITION_OWNED
        if (!reuse) {
            releaseDMARegion(arena);
            arena = NULL;
        }
#endif
        if (i >= 0) {
            checksum += result;
            if (latency) times[i] = now() - start;
        }
#ifndef CLYTH_POSITION_OWNED
        // Charge the first reusable allocation and the last release to the
        // timed campaign as well, while keeping allocator warmup comparable.
        if (reuse && i == -1) {
            releaseDMARegion(arena);
            arena = NULL;
        }
#endif
    }
#ifndef CLYTH_POSITION_OWNED
    if (arena) releaseDMARegion(arena);
#endif
#if !defined(CLYTH_POSITION_OWNED) && !defined(CLYTH_POSITION_AUDIT)
    if (peer >= 0 && pthread_join(worker, NULL)) abort();
#endif
    uint64_t elapsed = now() - total_start;
    if (times) qsort(times, (size_t)rounds, sizeof(*times), compare_latency);
    printf("{\"rounds\":%d,\"checksum\":%" PRId64 ",\"elapsedNs\":%" PRIu64
           ",\"prepNs\":%" PRIu64 ",\"p50Ns\":%" PRIu64 ",\"p95Ns\":%" PRIu64 ",\"rssKiB\":%ld",
           rounds, checksum, elapsed, prep, times ? times[(rounds-1)/2] : 0,
           times ? times[(size_t)(rounds-1)*95/100] : 0, peak_rss());
#ifdef CLYTH_POSITION_AUDIT
    if (directory_bytes || object_frees != objects) abort();
#ifndef CLYTH_POSITION_OWNED
    if (placed != (size_t)count * 8) abort();
#else
    if (objects != (size_t)count) abort();
#endif
    printf(",\"positionAllocs\":%zu,\"positionFrees\":%zu,\"blockAllocs\":%zu,"
           "\"directoryGrowths\":%zu,\"peakDirectoryBytes\":%zu,\"payloadCapacity\":%zu,"
           "\"peakUnusedPayload\":%zu,\"unusedAtEnd\":%zu,\"peakRequestedBytes\":%zu",
           objects, object_frees, blocks, directory_changes, directory_peak, capacity,
           peak_unused, capacity - placed, peak_bytes);
#endif
    puts("}");
    free(times);
    return 0;
}
