// SPDX-FileCopyrightText: 2026 Muhammad H. Ali
// SPDX-License-Identifier: MIT
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>

int32_t clyth_net_connect(int32_t port);
int32_t clyth_net_close(int32_t fd);

static int32_t connection = -1;
static unsigned opened, closed;

static void report(void) {
    fprintf(stderr, "connections opened=%u closed=%u\n", opened, closed);
    if (opened != 1 || closed != 1) abort();
}

int32_t clyth_http_test_connect(int32_t port) {
    int32_t fd = clyth_net_connect(port);
    if (fd >= 0) {
        if (opened || atexit(report)) abort();
        connection = fd;
        opened++;
    }
    return fd;
}

int32_t clyth_http_test_close(int32_t fd) {
    if (fd >= 0) {
        if (!opened || closed || fd != connection) abort();
        closed++;
    }
    return clyth_net_close(fd);
}
