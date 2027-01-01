// SPDX-FileCopyrightText: 2026 Muhammad H. Ali
// SPDX-License-Identifier: MIT
// Instrument only the Clyth application's allocator calls during one batch.
// Static audit storage avoids recursive allocation. Realloc retires the
// old logical allocation, even if mimalloc keeps the same address.
#include <stdio.h>
#include <stdlib.h>

extern size_t mi_usable_size(void *);

enum { slots = 32 };
static struct {
    void *ptr;
    size_t size;
} live[slots];
static int active;
static size_t calls, released, requested, peak, usable, usable_peak;

void start_batch(void) {
    active = 1;
}

static void discard(void *p) {
    if (!active || !p) return;
    for (int i = 0; i < slots; i++) {
        if (live[i].ptr != p) continue;
        requested -= live[i].size;
        usable -= mi_usable_size(p);
        live[i].ptr = NULL;
        released++;
        return;
    }
    abort();  // Missing or duplicate release.
}

static void *account(void *p, size_t size) {
    if (!active) return p;
    if (!p) abort();
    for (int i = 0; i < slots; i++) {
        if (live[i].ptr) continue;
        live[i].ptr = p;
        live[i].size = size;
        calls++;
        requested += size;
        usable += mi_usable_size(p);
        if (peak < requested) peak = requested;
        if (usable_peak < usable) usable_peak = usable;
        return p;
    }
    abort();  // Never silently drop an observation.
}

void *probe_malloc(size_t size) { return account(malloc(size), size); }
void *probe_calloc(size_t n, size_t size) { return account(calloc(n, size), n * size); }
void *probe_realloc(void *p, size_t size) {
    discard(p);
    return account(realloc(p, size), size);
}
void probe_free(void *p) {
    discard(p);
    free(p);
}

void end_batch(void) {
    if (!calls || calls != released || requested || usable) abort();
    printf("%zu %zu %zu %zu\n", calls, released, peak, usable_peak);
    exit(0);
}
