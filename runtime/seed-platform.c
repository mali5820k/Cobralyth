// SPDX-FileCopyrightText: 2022 Muhammad H. Ali (mali5820k)
// SPDX-License-Identifier: MIT
// Scalar I/O and dense int32 storage adapter. No parsing or code generation.
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <limits.h>

#include "platform.h"
extern int32_t clyth_program(void);
extern void clyth_globals_drop(void);
static unsigned char *source;
static int32_t source_size, source_capacity;
static int at_eof;
static _Thread_local int32_t failed;
#ifdef CLYTH_TYPED_EXCEPTIONS
#include "exceptions.h"
#endif
static _Thread_local int worker_context;
static _Thread_local const char *worker_error;
void clyth_worker_begin(void) { worker_context = 1; }
const char *clyth_worker_end(void) {
#ifdef CLYTH_TYPED_EXCEPTIONS
    // An unchecked C callback has no typed exceptional return ABI.
    const char *reason=pending_exception.native;
    if (!reason && failed) reason="exception in native callback";
    discard_exception(pending_exception);
    pending_exception=(ClythException){0};
    failed=0;
    return reason;
#else
    return worker_error;
#endif
}
int32_t clyth_failed(void) { return failed; }

static int finish(int code) {
    clyth_globals_drop();
    free(source);
#ifdef CLYTH_TYPED_EXCEPTIONS
    report_exception();
#endif
    if (fflush(stdout) != 0) return 1;
    return failed ? 1 : code;
}
static int32_t fatal(const char *message) {
#ifdef CLYTH_TYPED_EXCEPTIONS
    native_exception(message);
    if (worker_context && !worker_error) worker_error=message;
#else
    if (worker_context) worker_error=message;
    else fprintf(stderr, "%s\n", message);
    failed = 1;
#endif
    return 0;
}
int32_t clyth_failAt(int32_t offset, const Text *message) {
    fprintf(stderr, "byte %d: ", offset);
    fwrite(message->bytes, 1, (size_t)message->size, stderr);
    fputc('\n', stderr);
#ifdef CLYTH_TYPED_EXCEPTIONS
    native_exception(reported_diagnostic);
#else
    failed = 1;
#endif
    return 0;
}
extern int32_t core_capacity(int32_t current) __asm__("f.coreCapacity");
static int32_t grow(int32_t capacity) {
    int32_t next = core_capacity(capacity);
    if (next <= capacity) return fatal("capacity exhausted");
    return next;
}
int32_t clyth_sourceByte(int32_t index) {
    if (index < 0) return -1;
    while (index >= source_size && !at_eof) {
        int byte = getchar();
        if (byte == EOF) {
            if (ferror(stdin)) return fatal("input read failed");
            at_eof = 1;
        } else {
            if (source_size == source_capacity) {
                int32_t next = grow(source_capacity);
                if (!next) return 0;
                void *p = realloc(source, (size_t)next);
                if (!p) return fatal("source allocation failed");
                source = p;
                source_capacity = next;
            }
            source[source_size++] = (unsigned char)byte;
        }
    }
    return index < source_size ? source[index] : -1;
}
int32_t clyth_emitByte(int32_t byte) {
    if (putchar((unsigned char)byte) == EOF) fatal("output write failed");
    return 0;
}
int32_t clyth_emitNumber(int32_t n) {
    if (printf("%d", n) < 0) fatal("output write failed");
    return 0;
}
int32_t clyth_emitText(const Text *text) {
    if (fwrite(text->bytes, 1, (size_t)text->size, stdout) != (size_t)text->size) fatal("output write failed");
    return 0;
}
int32_t v_push(Vector *v, int32_t x) {
    if (v->size == v->capacity) {
        int32_t n = grow(v->capacity);
        if (!n) return 0;
        int32_t *p = realloc(v->data, (size_t)n * sizeof *p);
        if (!p) return fatal("vector allocation failed");
        v->data = p; v->capacity = n;
    }
    v->data[v->size++] = x;
    return 0;
}
int32_t v_size(const Vector *v) { return v->size; }
int32_t v_get(const Vector *v, int32_t index) {
    if (index < 0 || index >= v->size) return fatal("index out of range");
    return v->data[index];
}
void v_set(Vector *v, int32_t index, int32_t x) {
    if (index < 0 || index >= v->size) { fatal("index out of range"); return; }
    v->data[index] = x;
}
void v_drop(Vector *v) { free(v->data); *v = (Vector){0}; }
static int program_argc;
static char **program_argv;
int32_t clyth_net_arg_byte(int32_t arg, int32_t offset) {
    if (arg < 0 || arg >= program_argc || offset < 0) return -1;
    const unsigned char *s = (const unsigned char *)program_argv[arg];
    return (size_t)offset < strlen((const char *)s) ? s[offset] : -1;
}
int main(int argc, char **argv) {
    program_argc = argc;
    program_argv = argv;
    return finish(clyth_program());
}
int32_t clyth_textByte(const Text *text, int32_t i) {
    return i >= 0 && i < text->size ? text->bytes[i] : -1;
}

void v_copy(Vector *empty, const Vector *from) {
    if (from->size == 0) return;
    size_t bytes = (size_t)from->size * sizeof *from->data;
    int32_t *p = malloc(bytes);
    if (!p) { fatal("vector copy allocation failed"); return; }
    memcpy(p, from->data, bytes);
    *empty = (Vector){p, from->size, from->size};
}

// Native ABI contract: NULL means acquisition failed with no resource.
// A successful acquisition transfers exclusive authority to release_cell.
int32_t *clyth_acquire_cell(void) { return calloc(1, sizeof(int32_t)); }
void clyth_release_cell(int32_t *cell) { free(cell); }
void clyth_acquire_failed(void) { fatal("native resource acquisition failed"); }

// Stable object directory. Slots contain addresses of objects proved to outlive
// membership. Reallocating the directory cannot relocate a referenced object.
typedef struct { void **data; int32_t size, capacity; } Directory;
void d_push(Directory *d,void *object) {
    if (d->size==d->capacity) {
        int32_t n=grow(d->capacity);
        if (!n) return;
        void **p=realloc(d->data,(size_t)n*sizeof *p);
        if (!p) {fatal("directory allocation failed");return;}
        d->data=p;d->capacity=n;
    }
    d->data[d->size++]=object;
}
void d_remove(Directory *d,int32_t i) {
    if (i<0 || i>=d->size) {fatal("directory index out of range");return;}
    --d->size;
    memmove(d->data+i,d->data+i+1,(size_t)(d->size-i)*sizeof *d->data);
}
void d_clear(Directory *d) {d->size=0;}
void d_drop(Directory *d) {free(d->data);*d=(Directory){0};}
int32_t clyth_divide(int32_t a,int32_t b,int32_t remainder) {
    if (b==0) return fatal("division by zero");
    if (a==INT32_MIN && b==-1) {
        if (remainder) return 0;
        return fatal("integer division overflow");
    }
    return remainder ? a%b : a/b;
}

int32_t clyth_io_failed(const char *message) { return fatal(message); }
