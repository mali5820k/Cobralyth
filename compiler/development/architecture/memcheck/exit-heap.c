// SPDX-FileCopyrightText: 2026 Muhammad H. Ali
// SPDX-License-Identifier: MIT
// Diagnostic builds only. Walk the linked mimalloc heap after Clyth cleanup.
// No callback may allocate or free while mimalloc holds its heap lock.
#include <mimalloc.h>
#include <dirent.h>
#include <errno.h>
#include <limits.h>
#include <stdio.h>
#include <stdlib.h>
#include <unistd.h>
#include <time.h>

// The runtime itself owns allocations before main, even for an empty C
// program. Exclude only the exact startup addresses with matching size.
struct counts { size_t blocks, bytes; };
static struct counts initial;
static struct { void *address; size_t size; } startup[64];
static bool ready;
static bool visit(const mi_heap_t *heap, const mi_heap_area_t *area,
                  void *block, size_t size, void *arg) {
    (void)heap;
    (void)area;
    struct counts *total = arg;
    if (block != NULL) {
        if (total == &initial) {
            if (initial.blocks == sizeof startup / sizeof startup[0]) return false;
            startup[initial.blocks].address = block;
            startup[initial.blocks].size = size;
        } else {
            for (size_t i = 0; i < initial.blocks; i++) {
                if (startup[i].address == block && startup[i].size == size) return true;
            }
        }
        total->blocks++;
        total->bytes += size;
    }
    return true;
}

__attribute__((constructor(150))) static void before_program(void) {
    ready = mi_heap_visit_blocks(mi_heap_main(), true, visit, &initial);
}

static unsigned thread_count(void) {
    DIR *dir = opendir("/proc/self/task");
    if (!dir) return 0;
    unsigned count = 0;
    errno = 0;
    const struct dirent *entry;
    while ((entry = readdir(dir))) {
        if (entry->d_name[0] != '.') count++;
    }
    int failed = errno;
    return closedir(dir) == 0 && !failed ? count : 0;
}

// A joined Linux thread can remain visible in /proc briefly after the
// joiner wakes up. Only this diagnostic build retries the census. Never
// visit a heap if the task list is unreadable or still has another thread.
static bool single_thread(void) {
    const struct timespec delay = { .tv_nsec = 1000000 };
    for (unsigned attempt = 0; ; ++attempt) {
        unsigned count = thread_count();
        if (count <= 1) return count == 1;
        if (attempt == 20 || nanosleep(&delay, NULL) != 0) return false;
    }
}

__attribute__((destructor)) static void report_exit_heap(void) {
    const char *setting = getenv("CLYTH_MEMCHECK_FD");
    if (!setting) return;
    char *end;
    long fd = strtol(setting, &end, 10);
    if (*end || fd < 3 || fd > INT_MAX) return;
    if (!ready || !single_thread()) {
        dprintf((int)fd, "incomplete: need one thread and readable /proc/self/task\n");
        return;
    }
    struct counts total = {0};
    if (!mi_heap_visit_blocks(mi_heap_main(), true, visit, &total)) {
        dprintf((int)fd, "incomplete: allocator could not visit the heap\n");
        return;
    }
    dprintf((int)fd, "%ld %zu %zu\n", (long)getpid(), total.blocks, total.bytes);
}
