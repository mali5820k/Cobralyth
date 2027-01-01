// SPDX-FileCopyrightText: 2026 Muhammad H. Ali
// SPDX-License-Identifier: MIT
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>

static unsigned char *prelude;
static int32_t length;

// The experimental driver opens a private, hash-verified snapshot. Never
// interpret application stdin or a project configuration as trusted source.
__attribute__((constructor))
static void select_prelude(void) {
    const char *path = getenv("CLYTH_EXPERIMENTAL_PRELUDE");
    FILE *input = path ? fopen(path, "rb") : NULL;
    long size = 0;
    if (input && !fseek(input, 0, SEEK_END)) size = ftell(input);
    if (size > 0 && size <= 4 * 1024 * 1024 && !fseek(input, 0, SEEK_SET)) {
        prelude = malloc((size_t)size);
        if (prelude && fread(prelude, 1, (size_t)size, input) == (size_t)size) {
            length = (int32_t)size;
        }
    }
    if (input) fclose(input);
    if (!length) {
        fputs("Cannot load the selected target prelude\n", stderr);
        exit(2);
    }
}

__attribute__((destructor))
static void drop_prelude(void) { free(prelude); }

int32_t clyth_experimental_trustedLength(void) {
    return length;
}

int32_t clyth_experimental_trustedByte(int32_t index) {
    return index >= 0 && index < length ? prelude[index] : -1;
}
