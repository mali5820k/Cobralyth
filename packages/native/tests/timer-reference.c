// SPDX-FileCopyrightText: 2022 Muhammad H. Ali (mali5820k)
// SPDX-License-Identifier: MIT
// Pinned H2O lib/common/timerwheel.c is compiled separately and unmodified.
#include <inttypes.h>
#include <stdio.h>
#include "h2o/memory.h"
#include "h2o/timerwheel.h"

static h2o_timerwheel_entry_t timers[256];
static uint64_t digest;
static void fired(h2o_timerwheel_entry_t *entry) {
    digest=digest*131+(unsigned)(entry-timers+1);
}
int main(void) {
    h2o_timerwheel_t *w=h2o_timerwheel_create(3,37);
    for (int i=0;i<256;i++) {
        h2o_timerwheel_init_entry(timers+i,fired);
        h2o_timerwheel_link_abs(w,timers+i,(i*73%29)*2301);
    }
    for (int i=0;i<256;i+=11) { h2o_timerwheel_unlink(timers+i); h2o_timerwheel_link_abs(w,timers+i,71); }
    for (uint64_t now=37;now<=68500;now+=67) {
        digest=digest*131+h2o_timerwheel_get_wake_at(w);
        h2o_timerwheel_run(w,now);
    }
    if (h2o_timerwheel_get_wake_at(w)!=UINT64_MAX) return 1;
    h2o_timerwheel_destroy(w); printf("%" PRIu64 "\n",digest); return 0;
}
