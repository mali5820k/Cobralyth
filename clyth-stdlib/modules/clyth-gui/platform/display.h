// SPDX-FileCopyrightText: 2026 Muhammad H. Ali
// SPDX-License-Identifier: MIT
#pragma once
#ifndef _POSIX_C_SOURCE
#define _POSIX_C_SOURCE 200809L
#endif
#ifdef CLYTH_SDK_GLX
#define GL_GLEXT_PROTOTYPES 1
#include <GL/gl.h>
#include <GL/glx.h>
#else
#include <EGL/egl.h>
#include <GLES2/gl2.h>
#endif
#include <stdbool.h>
#include <poll.h>
#include <errno.h>
#include <time.h>
#include <stdint.h>
#include <stdio.h>

enum EventKind { WINDOW_CLOSE, WINDOW_SIZE, POINTER_MOVE, POINTER_DOWN, POINTER_UP, POINTER_WHEEL, KEY_PRESS, TEXT_INPUT, WINDOW_EXPOSE, WINDOW_TICK };
struct Surface {
#ifdef CLYTH_SDK_GLX
    Display *xdisplay;
    GLXContext glx;
    Window xwindow;
    GLuint backing, color;
    int saved_w, saved_h, x0, y0, x1, y1;
    struct Damage { int x, y, r, d; } damage[4];
    int count;
    GC gc;
    char *pixels;
    size_t cache;
    bool software;
    uint8_t *previous;
    size_t previous_length;
#else
#ifdef CLYTH_SDK_SHM
    struct Swap *swap;
    struct wl_shm *shm;
    struct wl_surface *native_surface;
#else
    EGLDisplay display;
    EGLContext context;
    EGLConfig config;
    EGLSurface surface;
#endif
#endif
    int w, h, scale;
    bool text_cursor;
    bool closing, fixed_scale, wayland_surface;
};
struct Bridge {
    struct Surface window;
    int to_core, from_core;
    GLuint program, texture, buffer;
    GLint dimensions;
    GLsizei vertices;
    uint8_t *stream;
    size_t capacity;
    const char *snapshot;
    bool captured, tracing, failed, once, latest;
    unsigned draws;
    int64_t next_tick;
};
// An animated frame requests a timer. Ordinary windows sleep until input.
static inline int64_t now_ms(void) {
    struct timespec ts;
    clock_gettime(CLOCK_MONOTONIC, &ts);
    return (int64_t)ts.tv_sec*1000 + ts.tv_nsec/1000000;
}
static inline int wait_tick(struct Bridge *b, int fd, short mask) {
    struct pollfd p={fd,mask,0};
    for (;;) {
        int64_t remaining=b->next_tick-now_ms();
        if (remaining<=0) return 0;
        int n=poll(&p,1,(int)remaining);
        if (n<0 && errno==EINTR) continue;
        if (n<0 || p.revents&(POLLERR|POLLHUP|POLLNVAL)) return -1;
        return n?p.revents:0;
    }
}
#ifndef CLYTH_SDK_GLX
bool egl_start(struct Surface *, EGLenum platform, void *native_display);
bool egl_window(struct Surface *, EGLNativeWindowType);
#endif
bool submit_shm(struct Bridge *);
bool gpu_start(struct Bridge *, const char *atlas);
bool send_input(struct Bridge *,int kind,int code,int value,int x,int y);
void gpu_stop(struct Bridge *);
int run_x11(struct Bridge *,const char *title,const char *atlas);
int run_wayland(struct Bridge *,const char *title,const char *atlas);
int native_key(unsigned long sym);
