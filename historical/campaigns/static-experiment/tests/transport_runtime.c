void estate_fallback_copy(void*a,void*b,void*c){(void)a;(void)b;(void)c;}
void estate_fallback_store(void*a,void*b,void*c){(void)a;(void)b;(void)c;}
void*estate_fallback_target(void*a){(void)a;return 0;}
void estate_fallback_copy_init(void*a,void*b,void*c){(void)a;(void)b;(void)c;}
#include "../static_transport.c"
#include <assert.h>
#include <unistd.h>
#include <sys/wait.h>
#include <signal.h>
static int drops;
static void destroy(void *p){assert(p);++drops;}
static void *make(void){return clyth_static_register(calloc(1,16),destroy);}
static void set(void **slot,void *p){*slot=p;clyth_static_store(slot,p);}
static void bad_double(void){void*p=make();clyth_static_discard(p);clyth_static_discard(p);}
static void bad_borrow(void){void *p=make(),*owner=p,*alias=p;clyth_static_local(&owner,p);clyth_static_borrow(&alias,p);set(&owner,NULL);}
static void bad_use(void){void*p=make();clyth_static_discard(p);clyth_static_check(&p,p);}
static void bad_generation(void){void*p=make(),*owner=p,*holder=NULL;set(&owner,p);uint64_t g=clyth_static_hold(&owner,&holder);clyth_static_resume(&owner,&holder,g+1);}
static void bad_missing(void){make();exit(0);}
static void publish(void *p){void *slot=NULL;set(&slot,p);}
static void bad_publication(void){void*p=clyth_static_register(calloc(1,16),publish);clyth_static_discard(p);}
int main(void){
 void *p=make(),*owner=p,*borrow=p;clyth_static_local(&owner,p);clyth_static_borrow(&borrow,p);clyth_static_check(&borrow,p);clyth_static_end_borrow(&borrow);clyth_static_clear(&owner);assert(drops==1);
 p=make();void *local=p;clyth_static_local(&local,p);clyth_static_return(p);void *slot=NULL;set(&slot,p);clyth_static_clear(&local);assert(drops==1);set(&slot,NULL);assert(drops==2);
 p=make();void *slots[2]={NULL,NULL};set(&slots[0],p);set(&slots[1],p);clyth_static_clear(&slots[0]);assert(drops==2);clyth_static_clear_range(slots,2);assert(drops==3);
 p=make();slot=p;set(&slot,p);void *holder=NULL;uint64_t g=clyth_static_hold(&slot,&holder);borrow=p;clyth_static_borrow(&borrow,p);void *next=make();set(&slot,next);clyth_static_check(&borrow,p);clyth_static_end_borrow(&borrow);clyth_static_resume(&slot,&holder,g);assert(drops==4);set(&slot,NULL);assert(drops==5);
 p=make();set(&slot,p);g=clyth_static_hold(&slot,&holder);clyth_static_resume(&slot,&holder,g);set(&slot,NULL);assert(drops==6);
 void(*cases[])(void)={bad_double,bad_borrow,bad_use,bad_generation,bad_missing,bad_publication};for(int i=0;i<6;i++){pid_t child=fork();assert(child>=0);if(!child){cases[i]();_exit(0);}int status;assert(waitpid(child,&status,0)==child);assert(WIFSIGNALED(status)&&WTERMSIG(status)==SIGABRT);}
 puts("STATIC_RUNTIME positive transfers/continuations PASS; six assertion probes PASS");return 0;
}

ClythEstate*clyth_estate_create(void){abort();}
void*clyth_estate_adopt(ClythEstate*e,void*p,bool c,void(*d)(void*)){(void)e;(void)p;(void)c;(void)d;abort();}
void clyth_estate_release(ClythEstate*e){(void)e;abort();}
