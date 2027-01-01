// SPDX-FileCopyrightText: 2026 Muhammad H. Ali
// SPDX-License-Identifier: MIT
#include <stdlib.h>
#include <string.h>
static void *resource[5];
static int position, frame_heap, samples, top;
void track(void *frame, void *child, void *vector, int heap, int deep) {
    if (!frame || !child || !vector || resource[0]) abort();
    memcpy(&resource[0], vector, sizeof(void *));
    resource[1]=vector; resource[2]=child; top=3+deep; resource[top]=frame;
    if (deep) {
        memcpy(&resource[3],frame,sizeof(void *));
        if (!resource[3]) abort();
    }
    for(int i=0;i<=top;++i) for(int j=0;j<i;++j) if(resource[j]==resource[i]) abort();
    position=0; frame_heap=heap;
}
void drop_entry(void *p, int index) {
    if (p==resource[index]) {
        if (position!=top-index) abort();
        ++position;
    }
}
void audit_free(void *p) {
    for(int i=0;p && i<=top;++i) if (p==resource[i]) {
        if (position!=top-1+i || (i==top && !frame_heap)) abort();
        ++position; return;
    }
    free(p);
}
void finish(void) {
    if(position!=2*top-1+frame_heap) abort();
    for(int i=0;i<top+frame_heap;++i) free(resource[i]);
    memset(resource,0,sizeof resource);++samples;
}
void count_decodes(void){if(samples!=4)abort();}
