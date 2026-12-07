// SPDX-FileCopyrightText: 2022 Muhammad H. Ali (mali5820k)
// SPDX-License-Identifier: MIT
// Native, pinned STC counted-string control. Never use strlen for data records.
#include <stdio.h>
#include <stdint.h>
#include <stdlib.h>
#include <time.h>
#include <stc/cstr.h>
#include <stc/csview.h>
static uint64_t tick(void) {
    struct timespec t;
    if (clock_gettime(CLOCK_MONOTONIC, &t)) abort();
    return (uint64_t)t.tv_sec*1000000000+t.tv_nsec;
}
int main(void) {
    FILE *f=fopen("corpus.bin","rb"); if (!f) return 1;
    int op=fgetc(f); uint64_t ns=0, ops=0, sum=0; int n;
    while ((n=fgetc(f))!=EOF) {
        char bytes[256]; if(fread(bytes,1,n,f)!=(size_t)n) return 2;
        cstr original=cstr_from_n(bytes,n);
        cstr pattern=cstr_from_n("\0x",2);
        uint64_t start=tick();
        for(int i=0;i<2048;i++) {
            if (op==1) {
                cstr copy=cstr_clone(original);
                if(n) {int pos=i%n; cstr_data(&copy)[pos]=(char)(i&127); sum+=(uint8_t)cstr_str(&original)[pos]+(uint8_t)cstr_str(&copy)[(pos+1)%n];}
                sum+=cstr_size(&copy); cstr_drop(&copy);
            } else if (op==2) {
                cstr copy=cstr_clone(original); cstr_append_sv(&copy,cstr_sv(&original));
                sum+=cstr_size(&copy); if(n) sum+=(uint8_t)cstr_str(&copy)[n+(i%n)]; cstr_drop(&copy);
            } else if (op==3) {
                int off=i%(n+1); csview s=cstr_sv(&original);
                isize_t at=csview_find_sv(c_sv(s.buf+off,s.size-off), cstr_sv(&pattern));
                if(at!=c_NPOS) sum+=1+off+at;
            } else {
                int off=i%(n+1); csview s=cstr_sv(&original); cstr slice=cstr_from_n(s.buf+off,n-off);
                sum+=cstr_size(&slice); if(n>off) sum+=(uint8_t)cstr_str(&slice)[0]; cstr_drop(&slice);
            }
        }
        ns+=tick()-start; ops+=2048; cstr_drop(&original); cstr_drop(&pattern);
    }
    if(ferror(f)) return 3;
    fclose(f); printf("%llu %llu %llu\n",(unsigned long long)ns,(unsigned long long)ops,(unsigned long long)sum);
}
