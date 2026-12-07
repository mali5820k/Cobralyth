// SPDX-FileCopyrightText: 2022 Muhammad H. Ali (mali5820k)
// SPDX-License-Identifier: MIT
#define _GNU_SOURCE
#undef NDEBUG
#include <assert.h>
#include <errno.h>
#include <malloc.h>
#include <pthread.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>

/* Credits for tested providers are kept with their pinned source releases. */
enum { workers=4, slots=1000 };
static void *cross[workers][slots];
static pthread_barrier_t ready;
static volatile size_t impossible = SIZE_MAX;
static void *worker(void *arg) {
    uintptr_t id=(uintptr_t)arg;
    for (unsigned i=0;i<slots;i++) {
        size_t len=i+1;
        unsigned char *p=calloc(len,1);
        assert(p && malloc_usable_size(p)>=len && p[len-1]==0);
        memset(p,(int)id,len);
        cross[id][i]=p;
    }
    pthread_barrier_wait(&ready);
    unsigned other=(id+1)%workers;
    for (unsigned i=0;i<slots;i++) {
        unsigned char *p=reallocarray(cross[other][i],i+2,2);
        assert(p && p[0]==other && p[i]==other);
        free(p);
    }
    return strdup("thread exits");
}
int main(void) {
    pthread_t t[workers];
    assert(!pthread_barrier_init(&ready,NULL,workers));
    for (uintptr_t i=0;i<workers;i++) assert(!pthread_create(&t[i],NULL,worker,(void*)i));
    for (int i=0;i<workers;i++) {
        void *p; assert(!pthread_join(t[i],&p)); assert(!strcmp(p,"thread exits")); free(p);
    }
    pthread_barrier_destroy(&ready);
    void *a=NULL; assert(!posix_memalign(&a,256,17)); assert(a && !((uintptr_t)a%256)); free(a);
    a=aligned_alloc(128,256); assert(a && !((uintptr_t)a%128)); free(a);
    char data[]="native managed input\n";
    FILE *f=fmemopen(data,sizeof(data)-1,"r"); assert(f);
    char *line=NULL; size_t cap=0; assert(getline(&line,&cap,f)==(ssize_t)(sizeof(data)-1)); fclose(f);
    assert(!strcmp(line,data)); unsigned char *old=(unsigned char*)line;
    errno=0; assert(!reallocarray(old,impossible,2) && errno==ENOMEM && !strcmp((char*)old,data));
    errno=0; assert(!realloc(old,impossible) && errno==ENOMEM && !strcmp((char*)old,data));
    errno=0; assert(!calloc(impossible,2) && errno==ENOMEM);
    free(old); free(NULL);
    char *cwd=getcwd(NULL,0); assert(cwd);free(cwd);
    char *str=NULL;assert(asprintf(&str,"%d",42)==2);assert(!strcmp(str,"42"));free(str);
    void *z=malloc(16);assert(z);void *r=realloc(z,0);assert(r==NULL);
    z=malloc(16);assert(z);assert(reallocarray(z,0,2)==NULL);
    return 0;
}
