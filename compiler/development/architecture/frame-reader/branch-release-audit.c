// SPDX-FileCopyrightText: 2026 Muhammad H. Ali
// SPDX-License-Identifier: MIT
#include <stdio.h>
#include <stdlib.h>

/* Independent test observer. Both calls execute the same compiled function.
   The taken arm releases the first record and the skipped arm releases the second. */
static void *pair[2];
static unsigned run, drops;

static void unexpected_order(void) {
    fprintf(stderr, "wrong record destruction order on call %u, after %u drops\n", run + 1, drops);
    abort();
}

void branch_order_start(void *first, void *second) {
    if (run >= 2 || pair[0] || !first || !second || first == second) unexpected_order();
    pair[0] = first;
    pair[1] = second;
}

void branch_order_drop(void *record) {
    if (!record || (record != pair[0] && record != pair[1])) return;
    if (drops >= 2 || record != pair[(run + drops) % 2]) unexpected_order();
    ++drops;
}

void branch_order_end(void) {
    if (!pair[0] || drops != 2) unexpected_order();
    pair[0] = pair[1] = NULL;
    drops = 0;
    ++run;
}
