// SPDX-FileCopyrightText: 2022 Muhammad H. Ali (mali5820k)
// SPDX-License-Identifier: MIT
#include <pthread.h>
#include <inttypes.h>
#include <stdio.h>
#include <time.h>
static void *worker(void *arg) { int *value=arg; *value=*value*3+1; return NULL; }
static uint64_t nanos(void) {
    struct timespec t; if (clock_gettime(CLOCK_MONOTONIC,&t)) return 0;
    return (uint64_t)t.tv_sec*1000000000+t.tv_nsec;
}
int main(void) {
    uint64_t start=nanos(); int sum=0;
    for (int i=0;i<1024;i++) { int value=i; pthread_t t;
        if (pthread_create(&t,NULL,worker,&value) || pthread_join(t,NULL)) return 2;
        sum+=value;
    }
    uint64_t elapsed=nanos()-start;
    if (sum!=1572352) return 1;
    printf("%" PRIu64 "\n",elapsed); return 0;
}
