// SPDX-FileCopyrightText: 2022 Muhammad H. Ali (mali5820k)
// SPDX-License-Identifier: MIT
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <time.h>
int32_t rlc_hit(float,float);
static int64_t stamp(void){struct timespec t;clock_gettime(CLOCK_MONOTONIC,&t);return (int64_t)t.tv_sec*1000000000+t.tv_nsec;}
int main(int argc,char**argv){if(argc!=3)return 2;int64_t n=atoll(argv[2]),sum=0,start=stamp();for(int64_t i=0;i<n;i++)sum+=rlc_hit((float)(i%400-200),(float)(i%200-100))!=0;int64_t elapsed=stamp()-start;printf("{\"elapsed_ns\":%lld,\"operations\":%lld,\"checksum\":%lld}\n",(long long)elapsed,(long long)n,(long long)sum);return 0;}
