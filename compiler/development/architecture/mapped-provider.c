// SPDX-FileCopyrightText: 2026 Muhammad H. Ali
// SPDX-License-Identifier: MIT
#define _GNU_SOURCE
#include <errno.h>
#include <fcntl.h>
#include <limits.h>
#include <stdint.h>
#include <stdlib.h>
#include <sys/mman.h>
#include <sys/stat.h>

typedef struct {
    const uint8_t *bytes;
    size_t length;
} Mapping;

// The experiment reuses the trusted DMA acquire/release ABI. The inherited
// descriptor is borrowed. Only sealed files can back this mapping.
int32_t *acquireDMARegion(void) {
    const char *text = getenv("CLYTH_ARCH_MAPPING_FD");
    if (!text || !*text) return NULL;
    char *end;
    errno = 0;
    long fd = strtol(text, &end, 10);
    if (errno || *end || fd < 0 || fd > INT_MAX) return NULL;
    int seals = fcntl((int)fd, F_GET_SEALS);
    int required = F_SEAL_WRITE | F_SEAL_SHRINK | F_SEAL_GROW;
    if (seals < 0 || (seals & required) != required) return NULL;
    struct stat stat;
    if (fstat((int)fd, &stat) || stat.st_size <= 0 || stat.st_size > INT_MAX) return NULL;
    size_t size = (size_t)stat.st_size;
    void *bytes = mmap(NULL, size, PROT_READ, MAP_PRIVATE, (int)fd, 0);
    if (bytes == MAP_FAILED) return NULL;
    Mapping *mapping = malloc(sizeof(*mapping));
    if (!mapping) {
        munmap(bytes, size);
        return NULL;
    }
    *mapping = (Mapping){bytes, size};
    return (int32_t *)mapping;
}

void releaseDMARegion(int32_t *resource) {
    Mapping *mapping = (Mapping *)resource;
    if (!mapping) return;
    if (munmap((void *)mapping->bytes, mapping->length)) abort();
    free(mapping);
}

int32_t clyth_arch_mapped_read(const Mapping *mapping, int32_t index) {
    if (!mapping || index < 0 || (size_t)index >= mapping->length) return -1;
    return mapping->bytes[index];
}
