// SPDX-FileCopyrightText: 2022 Muhammad H. Ali (mali5820k)
// SPDX-License-Identifier: MIT
// These calls replace only the designated backing allocation and release in test IR.
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

struct owner { unsigned char *address; size_t size; };
static struct owner owners[8];
static int allocations, releases, entropy_calls;

void *test_secret_alloc(size_t size) {
    if (getenv("FAIL_SECRET_ALLOC")) return NULL;
    if (allocations == 8) abort();
    unsigned char *ptr = malloc(size);
    if (ptr) {
        memset(ptr, 0xab, size);
        owners[allocations++] = (struct owner){ptr, size};
    }
    return ptr;
}
void test_secret_release(void *ptr) {
    for (int i = 0; i < allocations; ++i) {
        if (ptr == owners[i].address) {
            volatile unsigned char *bytes = ptr;
            for (size_t j = 0; j < owners[i].size; ++j) {
                if (bytes[j] != 0) abort();
            }
            owners[i].address = NULL;
            free(ptr);
            ++releases;
            return;
        }
    }
    abort();
}

int test_getentropy(void *ptr, size_t size) {
    if (size < 1 || size > 256) abort();
    ++entropy_calls;
    memset(ptr, 0x81, size);
    return getenv("FAIL_SECOND_FILL") && entropy_calls == 2 ? -1 : 0;
}
__attribute__((destructor)) static void report(void) {
    if (releases != allocations) abort();
    fprintf(stderr, "witness %d %d %d\n", allocations, releases, entropy_calls);
}
