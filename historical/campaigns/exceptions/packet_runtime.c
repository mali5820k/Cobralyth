/* Compiler-owned exception transport. Control flow and cleanup are generated
 * by Core. This module does not unwind, walk stacks, or install signal handlers. */
#include <stdio.h>
#include <stdint.h>
#include <stdlib.h>
#include <string.h>
typedef struct ClythExceptionType ClythExceptionType;
typedef struct { const ClythExceptionType *type; intptr_t offset; } ClythExceptionParent;
struct ClythExceptionType {const char *name; intptr_t count; const ClythExceptionParent *parents;};
typedef struct ClythExceptionPacket {
 void *value; const ClythExceptionType *type;
 void (*destroy)(void*); void* (*copy)(void*);
 void *estate; void *(*adopt)(void*); void (*release_estate)(void*);
 const char *message; const char *origin; intptr_t line;
 const char *trace[64]; unsigned count;
 int legacy;
} ClythExceptionPacket;
_Thread_local ClythExceptionPacket *clyth_exception_pending;
void clyth_exception_release(ClythExceptionPacket *p){
 if(!p)return;
 if(p->estate){p->release_estate(p->estate);}else{if(p->destroy)p->destroy(p->value);free(p->value);}
#ifdef CLYTH_GO_SEED
 free((void*)p->message);
#endif
 free(p);
}
void *clyth_exception_view_type(void *value,const ClythExceptionType *type,const char *name){
 if(strcmp(type->name,name)==0)return value;
 for(intptr_t i=0;i<type->count;i++){void *v=clyth_exception_view_type((char*)value+type->parents[i].offset,type->parents[i].type,name);if(v)return v;}
 return NULL;
}
void *clyth_exception_view(ClythExceptionPacket *p,const char *name){return p?clyth_exception_view_type(p->value,p->type,name):NULL;}
void clyth_exception_push(void *value,const ClythExceptionType *type,void(*destroy)(void*),void*(*copy)(void*),const char *message,const char *source,intptr_t line,void *(*adopt)(void*),void(*release_estate)(void*)){
 if(clyth_exception_pending){fputs("Fatal: exception while propagating another exception\n",stderr);exit(71);}
 ClythExceptionPacket *p=calloc(1,sizeof(*p));if(!p)abort();p->value=value;p->type=type;p->destroy=destroy;p->copy=copy;p->message=message;p->origin=source;p->line=line;p->adopt=adopt;p->release_estate=release_estate;if(adopt)p->estate=adopt(value);clyth_exception_pending=p;
}
ClythExceptionPacket *clyth_exception_take(void){ClythExceptionPacket *p=clyth_exception_pending;clyth_exception_pending=NULL;return p;}
void clyth_exception_restore(ClythExceptionPacket *p){if(clyth_exception_pending){fputs("Fatal: exception raised during exceptional cleanup\n",stderr);exit(71);}clyth_exception_pending=p;}
void clyth_exception_merge(ClythExceptionPacket *p){if(p)clyth_exception_restore(p);}
const char *clyth_exception_message(ClythExceptionPacket *p){
#ifdef CLYTH_GO_SEED
 return p->message;
#else
 void *base=clyth_exception_view(p,"Exception");return base?*(const char**)base:p->message;
#endif
}
intptr_t clyth_exception_legacy(ClythExceptionPacket *p){if(p->legacy)return p->legacy;if(clyth_exception_view(p,"NullPointerException"))return 2;if(clyth_exception_view(p,"ArithmeticException"))return 4;if(clyth_exception_view(p,"IOException"))return 5;return 1023;}
void clyth_exception_set_legacy(intptr_t kind){if(clyth_exception_pending)clyth_exception_pending->legacy=kind;}
ClythExceptionPacket *clyth_exception_clone(ClythExceptionPacket *p){if(!p||!p->copy)abort();ClythExceptionPacket *q=malloc(sizeof(*q));if(!q)abort();*q=*p;q->value=p->copy(p->value);q->estate=q->adopt?q->adopt(q->value):NULL; 
#ifdef CLYTH_GO_SEED
 q->message=p->message?strdup(p->message):NULL;
 if(p->message&&!q->message)abort();
#else
 q->message=clyth_exception_message(q);
#endif
 return q;
}
void clyth_exception_trace(const char *frame){ClythExceptionPacket *p=clyth_exception_pending;if(p&&p->count<64)p->trace[p->count++]=frame;}
_Noreturn void clyth_exception_uncaught(void){
 ClythExceptionPacket *p=clyth_exception_take();if(!p){fputs("Fatal: missing exception payload\n",stderr);exit(71);}
 fprintf(stderr,"Uncaught %s: %s\n at %s:%ld\ncall path:\n",p->type->name,clyth_exception_message(p)?clyth_exception_message(p):"",p->origin,(long)p->line);
 for(unsigned i=0;i<p->count;i++)fprintf(stderr,"  %s\n",p->trace[i]);
 clyth_exception_release(p);fputs("Program terminated with uncaught exception.\n",stderr);exit(70);
}
void clyth_exception_foreign_barrier(void){if(clyth_exception_pending){fputs("Clyth exception reached an untranslated extern C callback boundary.\n",stderr);clyth_exception_uncaught();}}

void clyth_exception_dispose(intptr_t packet){clyth_exception_release((ClythExceptionPacket*)packet);}

void *clyth_exception_owner(ClythExceptionPacket *p){return p&&p->estate?p->value:NULL;}

#ifdef CLYTH_GO_SEED
// The seed passes an owned NUL buffer alongside its typed payload.
void clyth_seed_exception_set_message(ClythExceptionPacket *packet, const char *message) {
    free((void*)packet->message);
    packet->message = message;
}
#endif
