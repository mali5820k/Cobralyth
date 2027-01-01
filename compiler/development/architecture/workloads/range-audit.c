// SPDX-FileCopyrightText: 2026 Muhammad H. Ali
// SPDX-License-Identifier: MIT
// Test-only observation of DownloadPart allocations inside a single HTTP request.
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

static void *parts[257];
static unsigned acquired, released, groups, group_attempts, wanted, active;
static int use_group, fail_group;


void range_begin(int count) {
    if (active || count < 0 || count > 256) abort();
    active = 1;
    wanted = (unsigned)count;
    use_group = getenv("RANGE_GROUPED") != NULL;
    fail_group = getenv("RANGE_FAIL_GROUP") != NULL;
}
static void *track(void *p) {
    if (p && active) {
        if (acquired >= 257) abort();
        parts[acquired++] = p;
    }
    return p;
}
void *range_reserve(size_t bytes) {
    ++group_attempts;
    if (fail_group) return NULL;
    void *p = malloc(bytes);
    if (p) ++groups;
    return track(p);
}
void *range_individual(size_t bytes) { return track(malloc(bytes)); }
void range_free(void *p) {
    if (p && active) {
        for (unsigned i = 0; i < acquired; ++i) {
            if (parts[i] == p) {
                parts[i] = NULL;
                ++released;
                break;
            }
        }
    }
    free(p);
}
void range_done(void) {
    unsigned should_attempt = use_group && wanted > 1;
    unsigned should_group = should_attempt && !fail_group;
    if (!active || groups != should_group || group_attempts != should_attempt ||
        acquired != (should_group ? 1 : wanted) || released != acquired) {
        fprintf(stderr,"range audit failed: n=%u acquired=%u released=%u groups=%u attempts=%u\n",
                wanted, acquired, released, groups, group_attempts);
        abort();
    }
    fprintf(stderr,"parts %u acquired %u released %u reservations %u attempts %u\n",
            wanted, acquired, released, groups, group_attempts);
    active = acquired = released = groups = group_attempts = 0;
}
