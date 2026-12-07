/* The upstream static override supplies musl's malloc family. Keep the existing
 * Clyth ABI for zero-size reallocations, including the array and libc aliases. */
#define realloc clyth_unused_upstream_realloc
#define reallocarray clyth_unused_upstream_reallocarray
#define __libc_realloc clyth_unused_upstream_libc_realloc
#include "static.c" /* unmodified upstream mimalloc implementation, MIT */
#undef __libc_realloc
#undef reallocarray
#undef realloc

void *realloc(void *old, size_t bytes) {
    if (bytes == 0) {
        mi_free(old);
        return NULL;
    }
    return mi_realloc(old, bytes);
}

void *reallocarray(void *old, size_t count, size_t size) {
    if (size != 0 && count > SIZE_MAX / size) {
        errno = ENOMEM;
        return NULL;
    }
    return realloc(old, count * size);
}

void *__libc_realloc(void *old, size_t bytes) {
    return realloc(old, bytes);
}
