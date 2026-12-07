/* Diagnostic-only host sanitizer harness; production remains Zig/musl. */
#include "../packet_runtime.c"
#include <assert.h>
#include <pthread.h>
#include <stdatomic.h>
#include <stddef.h>
static _Atomic long created, destroyed;
typedef struct {long code;struct {char *message;} base;} Payload;
static const ClythExceptionType base={"Exception",0,NULL};
static const ClythExceptionParent parents[]={{&base,offsetof(Payload,base)}};
static const ClythExceptionType detail={"Detail",1,parents};
static Payload *make(void){Payload *p=calloc(1,sizeof(*p));p->code=73;p->base.message=strdup("managed payload");atomic_fetch_add(&created,1);return p;}
static void drop(void *value){Payload *p=value;free(p->base.message);atomic_fetch_add(&destroyed,1);}
static void *copy(void *value){Payload *p=value;assert(p->code==73);return make();}
static void *adopt(void *value){void **estate=malloc(sizeof(void*));*estate=value;return estate;}
static void release(void *handle){void **estate=handle;drop(*estate);free(*estate);free(estate);}
static ClythExceptionPacket *published;
static void *producer(void *unused){(void)unused;Payload *p=make();clyth_exception_push(p,&detail,drop,copy,p->base.message,"packet_stress.c",42,adopt,release);clyth_exception_trace("producer");published=clyth_exception_take();assert(!clyth_exception_pending);return NULL;}
static void *consumer(void *arg){long rounds=(long)arg;for(long i=0;i<rounds;i++){
 ClythExceptionPacket *p=clyth_exception_clone(published);assert(clyth_exception_owner(p)==p->value);assert(clyth_exception_view(p,"Exception")==&((Payload*)p->value)->base);assert(!clyth_exception_view(p,"Other"));assert(!strcmp(clyth_exception_message(p),"managed payload"));
 clyth_exception_restore(p);for(int j=0;j<80;j++)clyth_exception_trace("consumer");assert(p->count==64);assert(clyth_exception_take()==p);assert(!clyth_exception_pending);clyth_exception_release(p);
 }return NULL;}
int main(void){pthread_t thread;assert(!pthread_create(&thread,NULL,producer,NULL));assert(!pthread_join(thread,NULL));pthread_t workers[8];for(int i=0;i<8;i++)assert(!pthread_create(&workers[i],NULL,consumer,(void*)5000L));for(int i=0;i<8;i++)assert(!pthread_join(workers[i],NULL));clyth_exception_release(published);assert(atomic_load(&created)==40001);assert(atomic_load(&destroyed)==40001);puts("PACKET_STRESS PASS 40001 payloads");return 0;}
