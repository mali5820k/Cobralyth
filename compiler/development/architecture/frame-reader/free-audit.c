// SPDX-FileCopyrightText: 2026 Muhammad H. Ali
// SPDX-License-Identifier: MIT
#include <stdlib.h>

static void *samples[2];
static unsigned used, releases[2];


void frame_audit_watch(void *ptr) {
    if (!ptr || used >= 2 || (used && samples[0] == ptr)) abort();
    samples[used++] = ptr;
}

void frame_audit_free(void *ptr) {
    for (unsigned i = 0; i < used; ++i) {
        if (samples[i] == ptr) {
            if (++releases[i] != 1) abort();
            // Quarantine until this decode finishes so allocator address reuse
            // cannot be mistaken for a second release of the original object.
            return;
        }
    }
    free(ptr);
}

void frame_audit_done(void) {
    if (used != 2) abort();
    for (unsigned i = 0; i < used; ++i) {
        if (releases[i] != 1) abort();
        free(samples[i]);
        releases[i] = 0;
    }
    used = 0;
}
