#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <time.h>
#include "cc.h"
static int batch(int seed, int kind) {
    if(kind==2){
        map(int,int) m; init(&m);
        for(int i=0;i<16384;i++) if(!insert(&m,(i*40503+seed)&16383,i+1))abort();
        int ok=1;
        for(int i=0;i<16384;i++){
            int *x=get(&m,(i*40503+seed)&16383);
            if(!x || *x!=i+1){ok=0;break;}
        }
        cleanup(&m); return ok;
    }
    if(kind==3){
        set(int) s; init(&s);
        for(int i=0;i<16384;i++) if(!insert(&s,(i*40503+seed)&16383))abort();
        int ok=1;
        for(int i=0;i<16384;i++) if(!get(&s,(i*40503+seed)&16383)){ok=0;break;}
        cleanup(&s); return ok;
    }
    vec(int) v; init(&v);
    for(int i=0;i<16384;i++) if(!push(&v,(i*40503+seed)&16383)) abort();
    int ok=1;
    for(int i=0;i<16384;i++) if(*get(&v,i)!=((i*40503+seed)&16383)) ok=0;
    cleanup(&v); return ok;
}
static uint64_t now(void){struct timespec t;clock_gettime(CLOCK_MONOTONIC,&t);return (uint64_t)t.tv_sec*1000000000+t.tv_nsec;}
int main(int argc,char**argv){
    if(argc<2 || argc>3)return 2;
    int kind=argc==3?atoi(argv[2]):1;
    if(kind<1 || kind>3)return 2;
    uint64_t origin=now();int bins[256]={0}, seed=173;
    for(int sec=1;sec<=atoi(argv[1]);sec++) {
        uint64_t end;
        do {
            uint64_t start=now();if(!batch(seed, kind))return 3;end=now();
            uint64_t ns=end-start;int shift=0;while(ns>=16 && shift<30){ns/=2;shift++;}int b=shift*8+ns;bins[b<256?b:255]++;
            seed=(seed+1)&16383;
        }while(end-origin<(uint64_t)sec*1000000000);
        printf("%llu",(unsigned long long)(end-origin));for(int b=0;b<256;b++){printf(" %d",bins[b]);bins[b]=0;}puts("");fflush(stdout);
    }
}
