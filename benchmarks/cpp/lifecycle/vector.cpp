#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <time.h>
#include <vector>
#include <unordered_map>
#include <unordered_set>
static bool batch(int seed, int kind) {
    if(kind==2){
        std::unordered_map<int,int> m;
        for(int i=0;i<16384;i++)m[(i*40503+seed)&16383]=i+1;
        for(int i=0;i<16384;i++)if(m.at((i*40503+seed)&16383)!=i+1)return false;
        return true;
    }
    if(kind==3){
        std::unordered_set<int> s;
        for(int i=0;i<16384;i++)s.insert((i*40503+seed)&16383);
        for(int i=0;i<16384;i++)if(!s.contains((i*40503+seed)&16383))return false;
        return true;
    }
    std::vector<int> v;
    for(int i=0;i<16384;i++)v.push_back((i*40503+seed)&16383);
    for(int i=0;i<16384;i++)if(v[i]!=((i*40503+seed)&16383))return false;
    return true;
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
