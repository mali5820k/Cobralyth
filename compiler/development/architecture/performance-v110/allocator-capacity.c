// SPDX-FileCopyrightText: 2026 Muhammad H. Ali
// SPDX-License-Identifier: MIT
// Qualification only. Use the installed target driver, libc and allocator.
#undef NDEBUG
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <assert.h>
#include <string.h>
#include <malloc.h>
#include <pthread.h>

enum { count = 4096, bytes = 49152 };
static unsigned char *blocks[count];

static void *consume(void *input) {
    (void)input;
    for (unsigned j = 0; j < count; j++) {
        // Odd multiplier visits every slot of a power-of-two table.
        unsigned i = (j * 2053u) % count;
        unsigned char *p = blocks[i];
        assert(p[0] == (i & 255) && p[bytes - 1] == (i >> 8));
        unsigned char *r = realloc(p, bytes + 1);
        assert(r && r[0] == (i & 255) && r[bytes - 1] == (i >> 8));
        free(r);
    }
    return NULL;
}

int main(void) {
    for (size_t n = 1; n <= 262144; n *= 2) {
        for (size_t size = n - 1; size <= n + 1; size++) {
            if (!size) continue;
            unsigned char *p = calloc(size, 1);
            assert(p && malloc_usable_size(p) >= size);
            assert(!((uintptr_t)p % 16) || size < 16);
            assert(!p[0] && !p[size - 1]);
            memset(p, 0x2c, size);
            free(p);
        }
    }
    // Keep 192 MiB allocated simultaneously. Touch both ends of each block.
    for (unsigned i = 0; i < count; i++) {
        unsigned char *p = malloc(bytes);
        assert(p && malloc_usable_size(p) >= bytes);
        p[0] = i & 255;
        p[bytes - 1] = i >> 8;
        blocks[i] = p;
    }
    pthread_t t;
    assert(!pthread_create(&t, NULL, consume, NULL));
    assert(!pthread_join(t, NULL));
    puts("192 MiB live capacity, cross-thread reallocation and release passed.");
    return 0;
}
