// SPDX-FileCopyrightText: 2026 Muhammad H. Ali
// SPDX-License-Identifier: MIT
// Test-only allocation accounting for an arena Path.
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>

enum Kind { Heap, VectorStorage, MapStorage, Kinds };
typedef struct { uintptr_t address; enum Kind kind; } Resource;
static Resource live[512];
static size_t active;
static unsigned acquired[Kinds], released[Kinds], refused, child_drops;

static void track(void *address, enum Kind kind) {
    if (!address) return;
    if (active == sizeof(live)/sizeof(*live)) abort();
    for (size_t i = 0; i < active; i++) if (live[i].address == (uintptr_t)address) abort();
    live[active++] = (Resource){(uintptr_t)address, kind};
    acquired[kind]++;
}

static enum Kind untrack(uintptr_t address) {
    for (size_t i = 0; i < active; i++) {
        if (live[i].address == address) {
            enum Kind kind = live[i].kind;
            released[kind]++;
            live[i] = live[--active];
            return kind;
        }
    }
    abort();
}

void *path_audit_malloc(size_t size) {
    void *result = malloc(size);
    track(result, Heap);
    return result;
}

void *path_audit_calloc(size_t count, size_t size) {
    void *result = calloc(count, size);
    track(result, Heap);
    return result;
}

void *path_audit_realloc(void *address, size_t size) {
    uintptr_t old = (uintptr_t)address;
    if (!size) abort();
    void *result = realloc(address, size);
    if (result && old != (uintptr_t)result) {
        enum Kind kind = old ? untrack(old) : Heap;
        track(result, kind);
    }
    return result;
}

void path_audit_free(void *address) {
    if (address) untrack((uintptr_t)address);
    free(address);
}

typedef struct { void *storage; int32_t length, capacity; } Directory;
extern void d_push(void *directory, void *item);

void path_audit_push(Directory *directory, void *item) {
    uintptr_t old = (uintptr_t)directory->storage;
    d_push(directory, item);
    if (old != (uintptr_t)directory->storage) {
        if (old && untrack(old) != VectorStorage) abort();
        track(directory->storage, VectorStorage);
    }
}

void *path_audit_map_malloc(size_t size) {
    if (getenv("CLYTH_PATH_FAIL_MAP")) {
        if (acquired[VectorStorage] != 1 || released[VectorStorage]) abort();
        if (refused) abort();
        refused++;
        return NULL;
    }
    void *result = malloc(size);
    track(result, MapStorage);
    return result;
}

void path_audit_child_drop(void) { child_drops++; }

void clyth_arch_path_audit_before_release(void) {
    if (active) abort();
    fprintf(stderr, "path heap=%u/%u vector=%u/%u map=%u/%u refused=%u before arena release\n",
            acquired[Heap], released[Heap], acquired[VectorStorage], released[VectorStorage],
            acquired[MapStorage], released[MapStorage], refused);
    if (child_drops) fprintf(stderr, "child drops=%u\n", child_drops);
}
