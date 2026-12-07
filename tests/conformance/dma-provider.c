// SPDX-FileCopyrightText: 2022 Muhammad H. Ali (mali5820k)
// SPDX-License-Identifier: MIT
// Test provider for the foreign ownership ABI. Never linked into the distribution.
#include <stdint.h>
#include <stdlib.h>
#include <stdio.h>
static int32_t cell;
static unsigned acquired, released;
int32_t *acquireDMARegion(void) {
    if (acquired++) abort();
    return &cell;
}
void releaseDMARegion(int32_t *address) {
    if (address != &cell || released++) abort();
    puts("provider released original address");
}
