// SPDX-FileCopyrightText: 2022 Muhammad H. Ali (mali5820k)
// SPDX-License-Identifier: MIT
#include <errno.h>
#include <pthread.h>
#include <stdlib.h>
// Only the standard adapter's references are redirected in an audit executable.
int __wrap_pthread_create(pthread_t *t,const pthread_attr_t *attr,void *(*entry)(void *),void *arg) {
    if (getenv("CLYTH_FAIL_THREAD_START")) return EAGAIN;
    return pthread_create(t,attr,entry,arg);
}
