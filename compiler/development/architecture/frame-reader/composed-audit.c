/* SPDX-FileCopyrightText: 2026 Muhammad H. Ali
 * SPDX-License-Identifier: MIT */
#include <stdio.h>
#include <stdlib.h>

/* Test-only replacement for the allocation sites in one measured function. */
static void *live[16];
static unsigned attempts, acquired, released, failure;

static void report(void) {
    for (size_t i = 0; i < sizeof live / sizeof *live; ++i)
        if (live[i]) abort();
    if (acquired != released) abort();
    fprintf(stderr, "%u attempts, %u acquired, %u freed\n", attempts, acquired, released);
}

void *composed_allocate(size_t bytes) {
    if (!attempts) {
        const char *setting = getenv("CLYTH_TEST_FAIL_AT");
        failure = setting ? (unsigned)strtoul(setting, NULL, 10) : 0;
        if (atexit(report)) abort();
    }
    if (++attempts == failure) return NULL;
    void *cell = malloc(bytes);
    if (!cell) abort();
    for (size_t i = 0; i < sizeof live / sizeof *live; ++i) {
        if (!live[i]) {
            live[i] = cell;
            ++acquired;
            return cell;
        }
    }
    abort();
}

void composed_free(void *cell) {
    for (size_t i = 0; i < sizeof live / sizeof *live; ++i) {
        if (cell && cell == live[i]) {
            live[i] = NULL;
            ++released;
            free(cell);
            return;
        }
    }
    abort();
}
