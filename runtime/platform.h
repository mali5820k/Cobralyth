// SPDX-FileCopyrightText: 2022 Muhammad H. Ali (mali5820k)
// SPDX-License-Identifier: MIT
#ifndef CLYTH_BOOTSTRAP_PLATFORM_H
#define CLYTH_BOOTSTRAP_PLATFORM_H
#include <stdint.h>
typedef struct { int32_t size; unsigned char bytes[]; } Text;
typedef struct { int32_t *data; int32_t size, capacity; } Vector;
// Native exceptional transport for the checked-result compiler. Kept outside
// ordinary user values, collection descriptors, and the direct pthread ABI.
typedef struct {
    const Text *identity;
    uintptr_t message;
    const char *native;
} ClythException;
void clyth_exception_save(ClythException *);
void clyth_exception_deliver(ClythException *);
int32_t clyth_failed(void);
int32_t clyth_io_failed(const char *);
void v_drop(Vector *);
int32_t v_push(Vector *,int32_t);
#endif
