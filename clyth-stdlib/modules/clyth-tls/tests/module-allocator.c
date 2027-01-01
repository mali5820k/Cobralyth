// SPDX-FileCopyrightText: 2022 Muhammad H. Ali (mali5820k)
// SPDX-License-Identifier: MIT
// Only the module under observation calls observed_{malloc,calloc,realloc}.
// Calls to free and realloc from its consumers also retire transferred storage.
#include <stdio.h>
#include <stdlib.h>
#include <unistd.h>

static void *live[512];
static unsigned calls, failures;

static size_t locate(void *p) {
    for (size_t i = 0; i < sizeof live / sizeof live[0]; ++i)
        if (live[i] == p) return i;
    return sizeof live / sizeof live[0];
}

static void *track(void *p) {
    if (p) {
        size_t i = locate(NULL);
        if (i == sizeof live / sizeof live[0] || locate(p) != sizeof live / sizeof live[0]) _exit(91);
        live[i] = p;
    }
    return p;
}

static int fail(void) {
    const char *at = getenv("CLYTH_FAIL_MODULE_ALLOCATION");
    if (++calls == (at ? strtoul(at, NULL, 10) : 0)) {
        ++failures;
        return 1;
    }
    return 0;
}

void *observed_malloc(size_t bytes) { return fail() ? NULL : track(malloc(bytes)); }
void *observed_calloc(size_t count, size_t bytes) { return fail() ? NULL : track(calloc(count, bytes)); }

static void *resize(void *p, size_t bytes, int origin) {
    if (!bytes) _exit(92);
    size_t i = p ? locate(p) : sizeof live / sizeof live[0];
    void *next = realloc(p, bytes);
    if (next && i < sizeof live / sizeof live[0]) live[i] = next;
    else if (origin) track(next);
    return next;
}
void *observed_realloc(void *p, size_t bytes) { return fail() ? NULL : resize(p, bytes, 1); }
void *consumer_realloc(void *p, size_t bytes) { return resize(p, bytes, 0); }

void observed_free(void *p) {
    if (p) {
        size_t i = locate(p);
        if (i < sizeof live / sizeof live[0]) live[i] = NULL;
    }
    free(p);
}

__attribute__((destructor)) static void finish(void) {
    unsigned remaining = 0;
    for (size_t i = 0; i < sizeof live / sizeof live[0]; ++i)
        if (live[i]) ++remaining;
    fprintf(stderr, "module allocations=%u injected=%u live=%u\n", calls, failures, remaining);
    if (remaining) _exit(93);
}
