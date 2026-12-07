// SPDX-FileCopyrightText: 2022 Muhammad H. Ali (mali5820k)
// SPDX-License-Identifier: MIT
#include <stddef.h>
// Linked into the development threading adapter. The launch frame has one
// owner, one pthread and suitably aligned storage for the concrete result.
typedef struct {
    pthread_t thread;
    void (*entry)(void *, void *);
    void (*discard)(void *);
    void *argument;
    ClythException failure;
    int joined, claimed;
    _Alignas(max_align_t) unsigned char value[];
} RoutineFrame;

static void *routine_entry(void *opaque) {
    RoutineFrame *frame=opaque;
    clyth_worker_begin();
    frame->entry(frame->argument,frame->value);
    clyth_exception_save(&frame->failure);
    return NULL;
}

void *clyth_routine_start(void (*entry)(void *,void *), void *arg, size_t bytes, void (*discard)(void *), size_t count) {
    if (bytes>SIZE_MAX-sizeof(RoutineFrame)) { clyth_io_failed("routine result too large"); return NULL; }
    size_t total=sizeof(RoutineFrame)+bytes;
    if (count>(SIZE_MAX-total)/sizeof(void *)) { clyth_io_failed("routine arguments too large"); return NULL; }
    RoutineFrame *frame=calloc(1,total+count*sizeof(void *));
    if (!frame) { clyth_io_failed("thread allocation failed"); return NULL; }
    frame->entry=entry; frame->argument=arg; frame->discard=discard;
    // Byte-copy pointer representations. The tail can follow a one-byte result.
    if (count) {
        frame->argument=frame->value+bytes;
        memcpy(frame->argument,arg,count*sizeof(void *));
    }
    if (pthread_create(&frame->thread,NULL,routine_entry,frame)) {
        free(frame); clyth_io_failed("worker creation failed"); return NULL;
    }
    return frame;
}
static void routine_wait(RoutineFrame *frame) {
    if (!frame->joined) {
        if (pthread_join(frame->thread,NULL)) abort();
        frame->joined=1;
    }
}
void *clyth_routine_result(RoutineFrame *frame) {
    if (!frame || frame->claimed) { clyth_io_failed("routine completion already consumed"); return NULL; }
    routine_wait(frame);
    frame->claimed=1;
    if (frame->failure.identity) { clyth_exception_deliver(&frame->failure); return NULL; }
    return frame->value;
}
void clyth_routine_release(uint64_t handle) {
    RoutineFrame *frame=(RoutineFrame *)(uintptr_t)handle;
    if (!frame) return;
    routine_wait(frame);
    if (!frame->claimed && !frame->failure.identity && frame->discard) frame->discard(frame->value);
    if (frame->failure.identity) clyth_exception_deliver(&frame->failure);
    free(frame);
}
