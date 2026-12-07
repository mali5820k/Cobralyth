// SPDX-FileCopyrightText: 2022 Muhammad H. Ali (mali5820k)
// SPDX-License-Identifier: MIT
// Benchmark adapters exercise the pinned public interfaces with their native layouts.
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <time.h>
#if defined(USE_CC)
#include "cc.h"
#define INIT list(int32_t) nodes; init(&nodes)
#define ADD(v) do { if(!push(&nodes,v)) abort(); } while(0)
#define FRONT(v) do { if(!insert(&nodes,first(&nodes),v)) abort(); } while(0)
#define WALK(l) for_each(&l,x)
#define DUP list(int32_t) other; if(!init_clone(&other,&nodes)) abort()
#define DROP(l) cleanup(&l)
#elif defined(USE_STC)
#define i_type Nodes, int32_t
#include <stc/list.h>
#define INIT Nodes nodes={0}
#define ADD(v) do { if(!Nodes_push_back(&nodes,v)) abort(); } while(0)
#define FRONT(v) do { if(!Nodes_push_front(&nodes,v)) abort(); } while(0)
#define WALK(l) for(Nodes_iter it=Nodes_begin(&l);it.ref;Nodes_next(&it)) for(int32_t *x=it.ref;x;x=NULL)
#define DUP Nodes other=Nodes_clone(nodes)
#define DROP(l) Nodes_drop(&l)
#else
#include "m-list.h"
M_LIST_DUALF_DEF(Nodes,int32_t)
#define INIT Nodes_t nodes; Nodes_init(nodes)
#define ADD(v) Nodes_push_back(nodes,v)
#define FRONT(v) Nodes_push_front(nodes,v)
#define WALK(l) for(Nodes_it_t it, *start=(Nodes_it(it,l),&it);start && !Nodes_end_p(it);Nodes_next(it)) for(const int32_t *x=Nodes_cref(it);x;x=NULL)
#define DUP Nodes_t other; Nodes_init_set(other,nodes)
#define DROP(l) Nodes_clear(l)
#endif
static uint64_t tick(void) {
    struct timespec t; if(clock_gettime(CLOCK_MONOTONIC,&t)) abort();
    return (uint64_t)t.tv_sec*1000000000+t.tv_nsec;
}
static int key(int i) { return (i*40503u)&65535; }
int main(int argc,char **argv) {
    if(argc!=3)return 1;
    int op=atoi(argv[1]),n=atoi(argv[2]),i=0;
    if(n<1 || n>262144 || op<1 || op>5)return 2;
    INIT;
    if(op>=3) for(i=0;i<n;i++)ADD(key(i));
    uint64_t sum=0, begin=tick();
    if(op==1)for(i=0;i<n;i++)ADD(key(i));
    if(op==2)for(i=0;i<n;i++)FRONT(key(i));
    if(op==3){WALK(nodes){sum+=*x;}}
    // Complete independent clone and destruction. Read the copy inside its lifetime.
    if(op==4){DUP; i=0; WALK(other){if(*x!=key(i++))abort();} if(i!=n)abort(); DROP(other);}
    if(op==5){DROP(nodes);}
    uint64_t elapsed=tick()-begin,expected=0;
    if(op!=5) {
        i=0; WALK(nodes){if(*x!=key(op==2?n-1-i:i))abort();expected+=*x;++i;}
        if(i!=n || (op==3 && sum!=expected))abort();
        DROP(nodes);
    }
    printf("%llu %d\n",(unsigned long long)elapsed,n);
}
