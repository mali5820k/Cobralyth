// SPDX-FileCopyrightText: 2022 Muhammad H. Ali (mali5820k)
// SPDX-License-Identifier: MIT
// Original counted-byte workloads and independent bytewise validation.
#define _GNU_SOURCE
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>
#include <unistd.h>
#include <sys/mman.h>
extern long operation(int,char*,char*,size_t,size_t,unsigned char);
static uint32_t next(uint32_t* state) {
    *state=*state*1664525u+1013904223u;
    return *state;
}
static long reference(int op,const unsigned char *a,const unsigned char *b,size_t n,size_t m,unsigned char val) {
    if(op==0) {for(size_t i=0;i<n;i++)if(a[i]==val)return i;return -1;}
    if(op==1) {
        if(!m)return 0;
        for(size_t i=0;m<=n && i<=n-m;i++) {
            size_t j=0;while(j<m && a[i+j]==b[j])++j;
            if(j==m)return i;
        }
        return -1;
    }
    if(op==2 || op==3) {
        for(size_t i=0;i<n;i++)if(a[i]!=b[i])return op==2?0:(a[i]>b[i]?1:-1);
        return op==2?1:0;
    }
    return 0;
}
static char *page(long ps) {
    char *p=mmap(0,ps*3,PROT_NONE,MAP_PRIVATE|MAP_ANONYMOUS,-1,0);
    if(p==MAP_FAILED || mprotect(p+ps,ps,PROT_READ|PROT_WRITE))abort();
    return p+ps;
}
static int check(void) {
    const long ps=sysconf(_SC_PAGESIZE);
    char *pa=page(ps),*pb=page(ps);
    unsigned trials=0;
    for(unsigned n=0;n<=257;n++)for(int end=0;end<2;end++)
    for(int op=0;op<6;op++)for(int scene=0;scene<5;scene++) {
        size_t m=op==1?(size_t[]){0,1,2,9,n+1}[scene]:n;
        char *a=pa+(end?ps-n:0),*b=pb+(end?ps-m:0);
        memset(pa,0x5a,ps);memset(pb,0x33,ps);
        for(unsigned i=0;i<n;i++)a[i]=(char)((i*17)%35);
        for(unsigned i=0;i<m;i++)b[i]=op==1?(char)((i*17+scene)%35):a[i];
        if(op==1 && n>=m && m && scene%2) memcpy(a+n-m,b,m);
        if((op==2||op==3) && n && scene) b[scene%2?n-1:0]^=(char)0xff;
        unsigned char val=(scene%2 && n)?(unsigned char)a[n-1]:255;
        long want=reference(op,(unsigned char*)a,(unsigned char*)b,n,m,val);
        long got=operation(op,a,b,n,m,val);
        if(got!=want || (op==4 && memcmp(a,b,n))) {fprintf(stderr,"bad op=%d n=%u m=%zu expected=%ld got=%ld\n",op,n,m,want,got);return 1;}
        if(op==5)for(unsigned i=0;i<n;i++)if((unsigned char)a[i]!=val)return 2;
        if(op>=4) {char *base=op==4?pb:pa;size_t lo=end?ps-n:0;
            for(size_t i=0;i<(size_t)ps;i++)if((i<lo||i>=lo+n)&&base[i]!=(op==4?0x33:0x5a))return 3;}
        ++trials;
    }
    printf("%u\n",trials);return 0;
}
static uint64_t now(void) {
    struct timespec t;clock_gettime(CLOCK_MONOTONIC,&t);return (uint64_t)t.tv_sec*1000000000+t.tv_nsec;
}
#ifdef FIXED_WINDOWS
extern long (*const fixed_windows[64])(const char *, const char *);
static int fixed_check(void) {
    long ps=sysconf(_SC_PAGESIZE);
    char *left=page(ps), *right=page(ps);
    unsigned trials=0, fn=0;
    for(int m=1;m<=8;m++) for(int delta=0;delta<4;delta++) for(int start=0;start<=1;start++,fn++) {
        int n=start+m+delta;
        for(int side=0;side<4;side++) for(int scene=-2;scene<=delta;scene++) {
            char *h=left+((side&1)?ps-n:0), *p=right+((side&2)?ps-m:0);
            memset(h,scene==-2?0:0xff,n);
            memset(p,0,m);
            if(scene>=0) memcpy(h+start+scene,p,m);
            long want=reference(1,(unsigned char*)h+start,(unsigned char*)p,n-start,m,0);
            if(want>=0) want+=start;
            long got=fixed_windows[fn](h,p);
            if(got!=want) {
                fprintf(stderr,"fixed m=%d start=%d delta=%d scene=%d expected=%ld got=%ld\n",
                        m,start,delta,scene,want,got);
                return 1;
            }
            trials++;
        }
    }
    if(munmap(left-ps,3*ps) || munmap(right-ps,3*ps)) return 2;
    printf("%u\n",trials);
    return 0;
}
#endif
int main(int argc,char**argv) {
#ifdef FIXED_WINDOWS
    if(argc==2 && !strcmp(argv[1],"fixed")) return fixed_check();
#endif
    if(argc==2)return check();
    if(argc!=7)return 4;
    enum {count=64};
    int op=atoi(argv[1]),n=atoi(argv[2]),scene=atoi(argv[3]),loops=atoi(argv[4]);
    uint32_t state=strtoul(argv[5],NULL,10);
    int m=atoi(argv[6]);
    if(op<0||op>5||n<2||m<1||m>n||loops<1)return 5;
    size_t stride=n+32;char *aa=malloc(count*stride),*bb=malloc(count*stride);
    if(!aa||!bb)return 6;
    long expected[count];unsigned char needle[count];
    for(int k=0;k<count;k++) {
        char *a=aa+k*stride+(k%16),*b=bb+k*stride+((k+7)%16);
        for(int i=0;i<n;i++)a[i]=scene==2?'a':(char)(next(&state)>>26);
        needle[k]=250;
        if(op==1) {
            for(int i=0;i<m;i++)b[i]=scene==2?'a':(char)(next(&state)>>26);
            b[scene==2?m/2:m-1]=(char)250;
            if((k&1)==0)memcpy(a+(scene==1?0:n-m),b,m);
        } else {
            memcpy(b,a,n);
            if(op==0 && !(k&1))a[scene==1?0:n-1]=(char)needle[k];
            if((op==2||op==3) && (k&1))b[scene==1?0:n-1]^=73;
        }
        expected[k]=reference(op,(unsigned char*)a,(unsigned char*)b,n,m,needle[k]);
    }
    for(int rep=0;rep<4;rep++) {
        long total=0,want=0;uint64_t begin=now();
        for(int i=0;i<loops;i++) {
            int k=(i*17)&63;
            total+=operation(op,aa+k*stride+(k%16),bb+k*stride+((k+7)%16),n,m,op==5?(unsigned char)i:needle[k]);
        }
        uint64_t ns=now()-begin;
        for(int i=0;i<loops;i++)want+=expected[(i*17)&63];
        if(want!=total)return 7;
        if(op==4||op==5) for(int k=0;k<count;k++) {
            char *a=aa+k*stride+(k%16),*b=bb+k*stride+((k+7)%16);
            if(op==4 && memcmp(a,b,n))return 8;
            if(op==5) {int last=loops-1;while(((last*17)&63)!=k)last--;for(int j=0;j<n;j++)if((unsigned char)a[j]!=(unsigned char)last)return 9;}
        }
        printf("%llu %ld\n",(unsigned long long)ns,total);
    }
    free(aa);free(bb);
}
