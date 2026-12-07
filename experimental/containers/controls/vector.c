// SPDX-FileCopyrightText: 2022 Muhammad H. Ali (mali5820k)
// SPDX-License-Identifier: MIT
#include <stdio.h>
#include <stdint.h>
#include <time.h>
#include <stdlib.h>
#ifdef USE_STC
#define T Vec,int32_t
#include <stc/vec.h>
#define START Vec v={0}
#define APPEND(x) do {if(!Vec_push(&v,x))abort();}while(0)
#define VALUE(i) (*Vec_at(&v,i))
#define FINISH Vec_drop(&v)
#elif defined(USE_CC)
#include "cc.h"
#define START vec(int32_t) v;init(&v)
#define APPEND(x) do {if(!push(&v,x))abort();}while(0)
#define VALUE(i) (*get(&v,i))
#define FINISH cleanup(&v)
#else
#include "m-array.h"
ARRAY_DEF(Vec,int32_t)
#define START Vec_t v;Vec_init(v)
#define APPEND(x) Vec_push_back(v,x)
#define VALUE(i) (*Vec_get(v,i))
#define FINISH Vec_clear(v)
#endif
static uint64_t tick(void){struct timespec t;if(clock_gettime(CLOCK_MONOTONIC,&t))abort();return (uint64_t)t.tv_sec*1000000000+t.tv_nsec;}
int main(void){
    FILE*f=fopen("size.bin","rb");if(!f)return 1;int n=fgetc(f)?262144:1024;fclose(f);
    START;uint64_t t=tick();
    for(int i=0;i<n;i++)APPEND((int32_t)((uint32_t)i*40503&65535));
    uint64_t ns=tick()-t,sum=0;
    for(int i=0;i<n;i++)sum+=VALUE(i);
    FINISH;printf("%llu %d %llu\n",(unsigned long long)ns,n,(unsigned long long)sum);
}
