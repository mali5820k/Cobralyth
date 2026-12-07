#define _GNU_SOURCE
#include <stdint.h>
#include <stdio.h>
#include <string.h>
#include <stdlib.h>
#include <time.h>
#include "cc.h"
#include "rapidhash.h"
#define CC_HASH int, { return rapidhash_withSeed(&val,sizeof val,0); }
#include "cc.h"
typedef struct { int id; } grouped;
#define CC_HASH grouped, {return (size_t)val.id/16;}
#include "cc.h"
#define CC_CMPR grouped, {return val_1.id-val_2.id;}
#include "cc.h"
static uint64_t now(void) {
    struct timespec ts; if(clock_gettime(CLOCK_MONOTONIC,&ts)) abort();
    return (uint64_t)ts.tv_sec*1000000000+ts.tv_nsec;
}
static int compare(const void *a,const void *b) {return *(const int*)a-*(const int*)b;}
static int key(int i,int n,int seed) {return (i*40503+seed)&(n-1);}
#define CHECK(e) do { if(!(e)) abort(); } while(0)
static size_t read_input(const char *name, char *bytes, size_t capacity) {
    FILE *f=fopen(name,"rb"); CHECK(f);
    size_t length=fread(bytes,1,capacity,f);
    CHECK(length>0 && !ferror(f) && feof(f)); CHECK(fclose(f)==0);
    return length;
}
static void counted_search(int n,int seed) {
    char text[512], hit[32], miss[32];
    size_t length=read_input("haystack.bin",text,sizeof text);
    size_t widths[]={read_input("hit.bin",hit,sizeof hit),read_input("miss.bin",miss,sizeof miss)};
    const char *needles[]={hit,miss};
    int64_t sum=0; uint64_t start=now();
    for(int i=0;i<n;i++){
        int k=key(i,n,seed), at=k&31;
        const char *p=memmem(text+at,length-at,needles[k&1],widths[k&1]);
        if(p) sum+=1+(p-text);
    }
    uint64_t elapsed=now()-start;
    printf("%llu %d %lld\n",(unsigned long long)elapsed,n,(long long)sum);
}
static void independent_copy(int n,int seed) {
    int *source=malloc(n*sizeof *source); CHECK(source);
    for(int i=0;i<n;i++) source[i]=key(i,n,seed);
    int index=seed&(n-1); int sum=0;
    uint64_t start=now();
    int *owned=malloc(n*sizeof *owned); CHECK(owned);
    memcpy(owned,source,n*sizeof *owned); owned[index]=-1;
    for(int i=0;i<n;i++) sum+=owned[i]==(i==index?-1:key(i,n,seed));
    free(owned);
    uint64_t elapsed=now()-start;
    for(int i=0;i<n;i++) CHECK(source[i]==key(i,n,seed));
    free(source); printf("%llu %d %d\n",(unsigned long long)elapsed,n,sum);
}
static void sample(int op,int n,int seed) {
    if(op==14){independent_copy(n,seed);return;}
    if(op==16){counted_search(n,seed);return;}
    int a[n]; vec(int) v; list(int) l; map(int,int) m; set(int) s;
    init(&v);init(&l);init(&m);init(&s);
    const char text[2][4]={{'a','b',0,'x'},{'a','b',0,'y'}};
    for(int i=0;i<n;i++) {
        if(op==4) CHECK(insert(&m,key(i,n,seed),0));
        if(op==5) CHECK(insert(&s,key(i,n,seed)));
        if(op==8) a[i]=key(i,n,seed);
    }
    int copy[n], *cursor=NULL;
    map(grouped,int) collisions;init(&collisions);
    if(op==12) CHECK(reserve(&collisions,n));
    if(op==9 || op==15) for(int i=0;i<n;i++) a[i]=key(i,n,seed);
    if(op==11) {CHECK(push(&l,-1));cursor=push(&l,-2);CHECK(cursor);CHECK(push(&l,-3));}
    double real=seed;
    int64_t sum=0; uint64_t start=now();
    switch(op) {
    case 1: for(int i=0;i<n;i++) a[key(i,n,seed)]=i;
            for(int i=0;i<n;i++) sum+=a[key(i,n,seed)];break;
    case 2: for(int i=0;i<n;i++) CHECK(push(&v,key(i,n,seed)));break;
    case 3: for(int i=0;i<n;i++) CHECK(push(&l,key(i,n,seed)));break;
    case 4: for(int i=0;i<n;i++) CHECK(insert(&m,key(i,n,seed),i+1));break;
    case 5: for(int i=0;i<n;i++) sum+=get(&s,key(i,n,seed)+n)==NULL;break;
    case 6: for(int i=0;i<n;i++){const char *p=text[key(i,n,seed)&1];
            for(int j=0;j<3;j++) if(memcmp(p+j,"\0x",2)==0){sum+=j+1;break;}}break;
    case 7: sum=seed;for(int i=0;i<n;i++) sum=(sum*1664525+1013904223)%2147483647;break;
    case 8: qsort(a,n,sizeof(int),compare);break;
    case 9: case 15: memcpy(copy,a,n*sizeof(*a));break;
    case 10: for(int i=0;i<n;i++) CHECK(insert(&l,first(&l),key(i,n,seed)));break;
    case 11: for(int i=0;i<n;i++){int *it=insert(&l,cursor,key(i,n,seed));CHECK(it);sum+=*it==key(i,n,seed);erase(&l,it);}break;
    case 12: for(int i=0;i<n;i++) CHECK(insert(&collisions,((grouped){key(i,n,seed)}),i+1));break;
    case 13: for(int i=0;i<n;i++) real=(real+key(i,n,seed))*0.5;break;
    default:abort();
    }
    uint64_t ns=now()-start;int j=0;
    if(op==2) {for_each(&v,x) sum+=*x==key(j++,n,seed);}
    if(op==3) {for_each(&l,x) sum+=*x==key(j++,n,seed);}
    if(op==4) for(int i=0;i<n;i++) sum+=*get(&m,key(i,n,seed))==i+1;
    if(op==8) for(int i=0;i<n;i++) sum+=a[i]==i;
    if(op==9 || op==15){copy[0]=-1;for(int i=0;i<n;i++)sum+=a[i]==key(i,n,seed) && copy[i]==(i?key(i,n,seed):-1);}
    if(op==10){for_each(&l,x)sum+=*x==key(n-1-j++,n,seed);}
    if(op==11) CHECK(size(&l)==3 && *cursor==-2);
    if(op==12)for(int i=0;i<n;i++)sum+=*get(&collisions,((grouped){key(i,n,seed)}))==i+1;
    if(op==13)sum=(int64_t)(real*1024);
    cleanup(&collisions);
    printf("%llu %d %lld\n",(unsigned long long)ns,(op==1||op==11)?2*n:n,(long long)sum);
    cleanup(&v);cleanup(&l);cleanup(&m);cleanup(&s);
}
int main(void) {
    int op,n,seed,reps;FILE *f=fopen("case.input","r");
    if(!f||fscanf(f,"%d %d %d %d",&op,&n,&seed,&reps)!=4||n<1||n>16384) return 2;
    fclose(f);while(reps-->0) sample(op,n,seed);return 0;
}
