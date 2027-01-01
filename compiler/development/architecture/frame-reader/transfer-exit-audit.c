// SPDX-FileCopyrightText: 2026 Muhammad H. Ali
// SPDX-License-Identifier: MIT
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

extern void d_push(void *, void *);
extern void clyth_acquire_failed(void);

struct directory { void **items; int length, capacity; };
static void *child, *buffer;
static struct directory *source;
static unsigned attempts, fail_at, released;

static void check_release(void) {
    if (released != 2 || attempts != (fail_at == 1 ? 1u : 2u)) abort();
    fprintf(stderr, "%u pushes, child buffer then descriptor released once\n", attempts);
    free(buffer);
    free(child);
}

void transfer_push(struct directory *directory, void *item) {
    if (!attempts) {
        const char *setting = getenv("CLYTH_TEST_FAIL_AT");
        fail_at = setting ? (unsigned)strtoul(setting, NULL, 10) : 0;
        source = directory;
        child = item;
        memcpy(&buffer, child, sizeof buffer);
        if (!child || !buffer || buffer == child || atexit(check_release)) abort();
    } else if (attempts != 1 || directory == source || source->length != 0 || child != item) {
        abort();
    }
    if (directory->length != 0) abort();
    if (++attempts == fail_at) { clyth_acquire_failed(); return; }
    d_push(directory, item);
    if (directory->length != 1 || directory->items[0] != item) abort();
}

void transfer_free(void *pointer) {
    if (pointer && pointer == buffer) {
        if (released++ != 0) abort();
    } else if (pointer && pointer == child) {
        if (released++ != 1) abort();
    } else {
        free(pointer);
    }
}
