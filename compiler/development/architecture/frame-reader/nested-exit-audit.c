// SPDX-FileCopyrightText: 2026 Muhammad H. Ali
// SPDX-License-Identifier: MIT
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

// Test-only. The existing vector layout starts with its data pointer.
// Keep freed addresses in quarantine until the end of one decode.
static void *watched[3];
static unsigned next_release;
static int packet_heap = 1;
static int check_packet_drop;
static unsigned packet_drops;
static void *failed_input[2];
static unsigned failed_releases;
enum { wrapper_count = 2 };
struct wrapper_record { void *address; unsigned frees, drops, heap; };
static struct wrapper_record wrappers[wrapper_count];

static void audit_failure(int line) {
    fprintf(stderr, "nested cleanup at line %d, resources=%u\n", line, next_release);
    for (unsigned i = 0; i < wrapper_count; ++i) {
        fprintf(stderr, "wrapper %u drops=%u frees=%u expected frees=%u\n",
                i, wrappers[i].drops, wrappers[i].frees, wrappers[i].heap);
    }
    abort();
}

void watch_wrapper(void *record, unsigned heap, unsigned index) {
    if (!record || index >= wrapper_count || wrappers[index].address || record == watched[2])
        audit_failure(__LINE__);
    for (unsigned i = 0; i < wrapper_count; ++i)
        if (wrappers[i].address == record) audit_failure(__LINE__);
    wrappers[index].address = record;
    wrappers[index].heap = heap;
}
void watch_wrapper_drop(void *record) {
    if (!record) return;
    for (unsigned i = 0; i < wrapper_count; ++i)
        if (record == wrappers[i].address && ++wrappers[i].drops != 1) audit_failure(__LINE__);
}

void watch_nested(void *record, void *vector) {
    if (!record || !vector || watched[2]) audit_failure(__LINE__);
    memcpy(&watched[0], vector, sizeof(void *));
    watched[1] = vector;
    watched[2] = record;
    if (!watched[0] || watched[0] == vector || watched[0] == record || vector == record) audit_failure(__LINE__);
}
void watch_owned_packet(void *record, void *vector, int heap) {
    watch_nested(record, vector);
    packet_heap = heap;
    check_packet_drop = 1;
}
void watch_packet_drop(void *record) {
    if (record && record == watched[2] &&
        (next_release || ++packet_drops != 1 || (failed_input[0] && failed_releases != 2)))
        audit_failure(__LINE__);
}
void nested_free(void *p) {
    for (unsigned i = 0; p && i < wrapper_count; ++i) {
        if (p == wrappers[i].address) {
            if (!wrappers[i].heap || ++wrappers[i].frees != 1) audit_failure(__LINE__);
            return;
        }
    }
    if (p) {
        for (unsigned i = 0; i < 2; ++i) {
            if (p == failed_input[i]) {
                if (i != failed_releases++) audit_failure(__LINE__);
                return;
            }
        }
        for (unsigned i = 0; i < 3; ++i) {
            if (p == watched[i]) {
                if (i != next_release++) audit_failure(__LINE__);
                return;
            }
        }
    }
    free(p);
}
void *nested_decline(size_t size, void *child) {
    if (!size || !child || !watched[2] || failed_input[1]) audit_failure(__LINE__);
    memcpy(&failed_input[0], child, sizeof(void *));
    if (!failed_input[0] || failed_input[0] == child) audit_failure(__LINE__);
    failed_input[1] = child;
    return NULL;
}
void nested_done(void) {
    if (next_release != 2u + packet_heap || (check_packet_drop && packet_drops != 1))
        audit_failure(__LINE__);
    if (failed_input[1] && failed_releases != 2) audit_failure(__LINE__);
    for (unsigned i = 0; i < wrapper_count; ++i) {
        struct wrapper_record *tracked = &wrappers[i];
        if (tracked->address && (tracked->drops != 1 || tracked->frees != tracked->heap))
            audit_failure(__LINE__);
        if (tracked->heap) free(tracked->address);
        *tracked = (struct wrapper_record){0};
    }
    for (unsigned i = 0; i < 3; ++i) {
        if (i != 2 || packet_heap) free(watched[i]);
        watched[i] = NULL;
    }
    for (unsigned i = 0; i < 2; ++i) { free(failed_input[i]); failed_input[i] = NULL; }
    packet_heap = 1; check_packet_drop = 0; packet_drops = 0; failed_releases = 0;
    next_release = 0;
}

static unsigned work_items;
void watch_next_packet(void *record, void *vector, int heap) {
    if (watched[2]) nested_done();
    watch_owned_packet(record, vector, heap);
    ++work_items;
}
void watch_next_heap(void *record, void *vector) {
    if (watched[2]) nested_done();
    watch_nested(record, vector);
    ++work_items;
}
void nested_batch_done(unsigned expected) {
    if (watched[2]) nested_done();
    if (work_items != expected) audit_failure(__LINE__);
    work_items = 0;
}
