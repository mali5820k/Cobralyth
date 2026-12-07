// SPDX-FileCopyrightText: 2022 Muhammad H. Ali (mali5820k)
// SPDX-License-Identifier: MIT
// Linked only in conformance binaries. The production ABI has no audit counters.
#include <stdio.h>
#include <stdlib.h>
#include <stdint.h>
#include <stddef.h>
#include <stdatomic.h>
#include <unistd.h>

extern void *malloc(size_t);
extern void *calloc(size_t,size_t);
extern void *realloc(void*,size_t);
extern void free(void*);
extern int32_t *clyth_acquire_cell(void);
extern void clyth_release_cell(int32_t*);
static _Atomic long live, reallocations;
static long acquisitions, releases, attempts;
static int32_t *cells[64];
static long order[64];
void *__wrap_malloc(size_t bytes) {
    void *p=malloc(bytes); if (p) live++; return p;
}
void *__wrap_calloc(size_t n,size_t size) {
    void *p=calloc(n,size); if (p) live++; return p;
}
// LLVM may fold a descriptor allocation and its initial zero store to calloc.
static _Atomic long descriptor_attempts;
static int descriptor_fails(void) {
    const char *at = getenv("CLYTH_AUDIT_FAIL_DESCRIPTOR_AT");
    long ordinal=++descriptor_attempts;
    const char *after = getenv("CLYTH_AUDIT_FAIL_DESCRIPTOR_FROM");
    return (at && ordinal == strtol(at,NULL,10)) || (after && ordinal >= strtol(after,NULL,10));
}
void *__wrap_descriptor_malloc(size_t n) {
    return descriptor_fails() ? NULL : __wrap_malloc(n);
}
void *__wrap_descriptor_calloc(size_t n, size_t size) {
    return descriptor_fails() ? NULL : __wrap_calloc(n,size);
}
void *__wrap_realloc(void *old,size_t size) {
    long ordinal=++reallocations;
    // This fixture has one int32 vector. Observe its previously allocated
    // extent before either a real growth or an injected failure.
    if (getenv("CLYTH_AUDIT_COUNTED_PREFIX")) {
        static size_t previous_bytes;
        if (old) {
            for (size_t i=0; i<previous_bytes/sizeof(int32_t); ++i)
                if (((int32_t*)old)[i] != (int32_t)i*3) _exit(94);
        }
        previous_bytes=size;
    }
    const char *fail=getenv("CLYTH_AUDIT_FAIL_REALLOC_AT");
    if (fail && ordinal==strtol(fail,NULL,10)) return NULL;
    int fresh=old==NULL; void *p=realloc(old,size);
    if (p && fresh) live++;
    return p;
}
void __wrap_free(void *p) { if (p) live--; free(p); }
int32_t *__wrap_clyth_acquire_cell(void) {
    attempts++;
    const char *fail=getenv("CLYTH_AUDIT_FAIL_AT");
    if (fail && attempts==strtol(fail,NULL,10)) return NULL;
    int32_t *p=clyth_acquire_cell(); if (p) { if (acquisitions==64) _exit(92); cells[acquisitions++]=p; }
    return p;
}
void __wrap_clyth_release_cell(int32_t *p) {
    if (!p) _exit(90);
    long i=0; while (i<acquisitions && cells[i]!=p) i++;
    if (i==acquisitions) _exit(93);
    cells[i]=NULL; order[releases++]=i+1;
    clyth_release_cell(p);
}
__attribute__((destructor)) static void audit(void) {
    fprintf(stderr,"CLEANUP live=%ld acquired=%ld released=%ld attempts=%ld\n",live,acquisitions,releases,attempts);
    if (getenv("CLYTH_AUDIT_REPORT_REALLOCS"))
        fprintf(stderr,"growth-attempts %ld\n",(long)reallocations);
    if (getenv("CLYTH_AUDIT_REPORT_DESCRIPTORS"))
        fprintf(stderr,"descriptor-attempts %ld\n",(long)descriptor_attempts);
    fputs("release-order",stderr);
    for(long i=0;i<releases;i++) fprintf(stderr," %ld",order[i]);
    fputc('\n',stderr);
    if (live || acquisitions!=releases) _exit(91);
}
