void *clyth_estate_target(void*);
void clyth_estate_store(void*,void*,void*);
void estate_fallback_copy(void*,void*,void*);
void estate_fallback_store(void*,void*,void*);
void *estate_fallback_target(void*);
void estate_fallback_copy_init(void*,void*,void*);
static struct StObject *st_probe(void*);
static _Bool st_movable(struct StObject*);
/* Internal aggressive-static experiment. No estate adoption or reference-count
 * ownership here. One owner slot, explicit moves, checked borrows and retained
 * continuation holders. Deliberately diagnostic, single-thread only. */
#include <stdio.h>
#include <stdlib.h>
#include <stdint.h>
#include <stdbool.h>
#include <string.h>
#define ST_MAX_OBJECTS 32768
#define ST_MAX_SLOTS 131072
struct StObject {void *ptr;void (*destroy)(void*);void *owner;uint64_t generation;unsigned borrows;unsigned state;bool may_share;};
struct StSlot {void *slot;struct StObject *object;uint64_t transferred_generation;void *container;int kind;bool internal;bool borrow;bool dead_borrow;};
static struct StObject st_objects[ST_MAX_OBJECTS];static size_t st_count;
static struct StSlot st_slots[ST_MAX_SLOTS];static size_t st_slot_count;
static uint32_t st_object_index[65536],st_slot_index[262144];
static size_t st_hash(void*p,size_t mask){uint64_t x=(uint64_t)(uintptr_t)p;x^=x>>33;x*=UINT64_C(0xff51afd7ed558ccd);x^=x>>33;return (size_t)x&mask;}
static uint64_t st_created,st_destroyed,st_promoted,st_moves,st_reads;
static void st_fail(const char *why,void *ptr){fprintf(stderr,"STATIC_OWNERSHIP_ASSERT %s object=%p\n",why,ptr);abort();}
static struct StObject *st_probe(void *p){if(!p)return NULL;size_t h=st_hash(p,65535);while(st_object_index[h]){struct StObject*o=&st_objects[st_object_index[h]-1];if(o->ptr==p)return o->state==4?NULL:o;h=(h+1)&65535;}return NULL;}
static struct StObject *st_find(void*p){struct StObject*o=st_probe(p);if(!o&&p)st_fail("untracked ownership/publication",p);return o;}
static struct StSlot *st_slot(void *slot){if(!slot)st_fail("null ownership slot",slot);size_t h=st_hash(slot,262143);while(st_slot_index[h]){struct StSlot*s=&st_slots[st_slot_index[h]-1];if(s->slot==slot)return s;h=(h+1)&262143;}if(st_slot_count==ST_MAX_SLOTS)st_fail("slot capacity",slot);struct StSlot*s=&st_slots[st_slot_count++];s->slot=slot;st_slot_index[h]=(uint32_t)st_slot_count;return s;}
static struct StSlot *st_slot_probe(void *slot){if(!slot)return NULL;size_t h=st_hash(slot,262143);while(st_slot_index[h]){struct StSlot*s=&st_slots[st_slot_index[h]-1];if(s->slot==slot)return s;h=(h+1)&262143;}return NULL;}
static void st_end(struct StSlot *s){if(s->borrow&&s->object&&!s->internal){if(!s->object->borrows)st_fail("borrow underflow",s->object->ptr);--s->object->borrows;}s->borrow=false;s->internal=false;s->object=NULL;}
static void st_promote(struct StObject *o);
static void st_drop(struct StObject *o){if(!o)return;if(o->state!=1)st_fail("double free/terminal generation reuse",o->ptr);if(o->borrows){if(o->may_share){st_promote(o);return;}st_fail("cleanup while borrow is live",o->ptr);}o->state=2;o->owner=NULL;if(o->destroy)o->destroy(o->ptr);o->state=3;++st_destroyed;
 /* Quarantine backing until final diagnostic teardown, so a stale alias cannot
  * masquerade as a new malloc generation at the same address. */
}
static void st_report(void){size_t live=0;for(size_t i=0;i<st_count;i++){if(st_objects[i].state==1)++live;else if(st_objects[i].state==3)free(st_objects[i].ptr);}fprintf(stderr,"STATIC_TRANSPORT created=%llu destroyed=%llu promoted=%llu moves=%llu reads=%llu live=%zu\n",(unsigned long long)st_created,(unsigned long long)st_destroyed,(unsigned long long)st_promoted,(unsigned long long)st_moves,(unsigned long long)st_reads,live);if(live)st_fail("missing terminal cleanup",NULL);}
void *clyth_static_register(void *p,void (*d)(void*)){if(!p)st_fail("allocation failed",p);if(!st_count)atexit(st_report);if(st_count==ST_MAX_OBJECTS)st_fail("object capacity",p);struct StObject *o=&st_objects[st_count++];*o=(struct StObject){.ptr=p,.destroy=d,.generation=++st_created,.state=1};size_t h=st_hash(p,65535);while(st_object_index[h]&&st_objects[st_object_index[h]-1].ptr!=p)h=(h+1)&65535;st_object_index[h]=(uint32_t)st_count;return p;}
void clyth_static_check(void *slot,void *p){if(!p)return;struct StObject *o=st_find(p);if(o->state!=1)st_fail("use after terminal clear",p);struct StSlot *s=st_slot(slot);if(s->object&&s->object!=o)st_fail("old/new generation confusion",p);++st_reads;}
void clyth_static_end_borrow(void *slot){struct StSlot *s=st_slot(slot);if(s->borrow)st_end(s);s->dead_borrow=true;}
void clyth_static_borrow(void *slot,void *p){struct StSlot *s=st_slot(slot);st_end(s);if(!p)return;struct StObject *o=st_find(p);if(o->state!=1)st_fail("borrow after terminal",p);s->dead_borrow=false;s->object=o;s->borrow=true;++o->borrows;}
static struct StObject *st_take_owned(struct StSlot *s);
void clyth_static_local(void *slot,void *p){struct StSlot*s=st_slot(slot);struct StObject*o=st_find(p);if(o&&o->state!=1)st_fail("local binds dead generation",p);if(s->object==o&&o)return;struct StObject*old=st_take_owned(s);if(o){s->dead_borrow=false;s->object=o;if(!o->owner){o->owner=slot;s->kind=1;++st_moves;}else{s->borrow=true;++o->borrows;}}if(old)st_drop(old);}
static struct StObject *st_take_owned(struct StSlot *s){struct StObject *o=s->object;if(o&&o->owner==s->slot){o->owner=o;s->object=NULL;s->borrow=false;return o;}st_end(s);return NULL;}
void clyth_static_store(void *slot,void *p){struct StSlot *s=st_slot(slot);struct StObject *next=st_find(p);if(next&&next->state!=1)st_fail("publication after static transfer/destruction",p);if(s->object==next&&next&&next->owner==slot)return;struct StObject *old=st_take_owned(s);if(next){if(next->owner){struct StSlot *origin=st_slot(next->owner);if(origin->object!=next||origin->borrow)st_fail("owner lineage mismatch",p);if(origin->dead_borrow){origin->object=NULL;}else{origin->borrow=true;++next->borrows;}}next->owner=slot;s->dead_borrow=false;s->kind=3;s->object=next;++st_moves;}if(old)st_drop(old);}
void clyth_static_clear(void *slot){struct StObject *old=st_take_owned(st_slot(slot));estate_fallback_store(NULL,slot,NULL);if(old)st_drop(old);}
void clyth_static_clear_range(void **slots,uint64_t count){for(uint64_t i=0;i<count;i++)clyth_static_end_borrow(&slots[i]);for(uint64_t i=0;i<count;i++)clyth_static_clear(&slots[i]);}
void clyth_static_return(void *p){struct StObject *o=st_probe(p);if(!o)return;if(o->state!=1)st_fail("return dead generation",p);if(o->owner&&!st_movable(o))return;if(o->owner){struct StSlot *s=st_slot(o->owner);if(s->borrow||s->object!=o)st_fail("return owner mismatch",p);s->borrow=true;++o->borrows;}o->owner=NULL;}
void clyth_static_discard(void *p){struct StObject *o=st_probe(p);if(o&&!o->owner)st_drop(o);}
uint64_t clyth_static_hold(void *owner_slot,void *holder){struct StSlot *s=st_slot(owner_slot);if(!s->object)return 0;struct StObject *o=s->object;if(o->owner!=owner_slot){if(s->borrow)return 0;st_fail("retained holder is not owner",o->ptr);}struct StSlot *h=st_slot(holder);if(h->object)st_fail("holder occupied",o->ptr);s->borrow=true;++o->borrows;h->object=o;h->kind=4;o->owner=holder;return o->generation;}
void clyth_static_resume(void *owner_slot,void *holder,uint64_t generation){struct StSlot *h=st_slot(holder);if(!generation){if(h->object)st_fail("unexpected holder generation",holder);return;}struct StObject *o=h->object;if(!o&&h->transferred_generation==generation){h->transferred_generation=0;return;}if(o&&o->state==4&&o->generation==generation){h->object=NULL;h->borrow=false;estate_fallback_store(NULL,holder,NULL);return;}if(!o||o->generation!=generation)st_fail("old/new generation confusion",holder);if(o->owner!=holder){if(!h->borrow)st_fail("transferred continuation owner mismatch",holder);st_end(h);return;}struct StObject*container=st_probe(st_slot(owner_slot)->container);if((!container||container->state==1)&&*(void**)owner_slot==o->ptr){struct StSlot *s=st_slot(owner_slot);if(s->object!=o||!s->borrow)st_fail("replacement generation alias",o->ptr);st_end(s);s->object=o;h->object=NULL;o->owner=owner_slot;}else{st_drop(o);h->object=NULL;}}

void clyth_static_publish(void *p){if(p)st_fail("ownership publication after static transfer",p);}
void clyth_static_end_range(void **slots,uint64_t count){for(uint64_t i=0;i<count;i++)clyth_static_end_borrow(&slots[i]);}
void clyth_static_result(void *p,void *source){struct StObject *o=st_probe(p);if(!o)return;if(o->state!=1)st_fail("return dead generation",p);if(source&&o->owner==source)clyth_static_return(p);}
void clyth_static_copy_range(void **destination,void **source,uint64_t n,bool move){for(uint64_t i=0;i<n;i++){void*p=source[i];if(st_probe(p)){struct StSlot*origin=st_slot(&source[i]);if(move||(origin->object&&origin->object->owner==&source[i]&&origin->dead_borrow))clyth_static_store(&destination[i],p);else clyth_static_borrow(&destination[i],p);}else estate_fallback_copy_init(NULL,&destination[i],&source[i]);}}


void *clyth_static_custody(void *slot,void *p){if(st_probe(p)){clyth_static_check(slot,p);return p;}return clyth_estate_target(slot);}
void clyth_static_hybrid_local(void *slot,void *p,void *custody,bool borrow){if(st_probe(p)){if(borrow)clyth_static_borrow(slot,p);else clyth_static_local(slot,p);estate_fallback_store(NULL,slot,NULL);}else{struct StObject *old=st_take_owned(st_slot(slot));clyth_estate_store(NULL,slot,custody);if(old)st_drop(old);}}
void clyth_static_hybrid_store(void *owner,void *slot,void *p,void *custody){if(st_probe(owner))owner=NULL;if(st_probe(p)){clyth_static_store(slot,p);estate_fallback_store(owner,slot,NULL);}else{struct StObject *old=st_take_owned(st_slot(slot));clyth_estate_store(owner,slot,custody);if(old)st_drop(old);}}
void clyth_static_global(void *slot,void *p,void *custody){if(st_probe(p)||st_probe(custody))st_fail("ownership publication after static transfer",p);clyth_estate_store(NULL,slot,custody);}

/* ABI compatibility dispatch. Static anchors travel through custody cells but
 * are never adopted, estate-rooted or ownership-reference-counted. Unknown
 * targets continue through the unchanged estate implementation. */
void clyth_estate_store(void *owner,void *slot,void *target){
 struct StObject *o=st_probe(target);void *dynamic_owner=st_probe(owner)?NULL:owner;
 if(o){if(o->state!=1)st_fail("publication after static transfer/destruction",target);struct StSlot*s=st_slot(slot);if(s->object==o&&o->owner==slot){estate_fallback_store(dynamic_owner,slot,NULL);return;}struct StObject*old=st_take_owned(s);clyth_static_borrow(slot,target);if(owner==target){s->internal=true;if(!o->borrows)st_fail("internal borrow count",target);--o->borrows;}estate_fallback_store(dynamic_owner,slot,NULL);if(old)st_drop(old);}
 else{struct StObject*old=st_take_owned(st_slot(slot));estate_fallback_store(dynamic_owner,slot,target);if(old)st_drop(old);}
}
void *clyth_estate_target(void *slot){struct StSlot*s=st_slot_probe(slot);if(s&&s->object)return s->object->ptr;return estate_fallback_target(slot);}
void clyth_estate_copy(void *owner,void *destination,void *source){if(!source){struct StObject*old=st_take_owned(st_slot(destination));estate_fallback_copy(st_probe(owner)?NULL:owner,destination,NULL);if(old)st_drop(old);return;}struct StSlot*s=st_slot(source);if(s->object){if(destination==source){if(owner&&s->object->owner==destination){s->kind=2;s->container=owner;}return;}clyth_estate_store(owner,destination,s->object->ptr);}else{struct StObject*old=st_take_owned(st_slot(destination));estate_fallback_copy(st_probe(owner)?NULL:owner,destination,source);if(old)st_drop(old);}}
void clyth_estate_copy_init(void *owner,void *destination,void *source){clyth_estate_copy(owner,destination,source);}
void clyth_estate_clear_range(void **slots,size_t n){for(size_t i=0;i<n;i++)clyth_estate_store(NULL,&slots[i],NULL);}
void clyth_static_free(void *p){struct StObject*o=st_probe(p);if(!o)st_fail("untracked static free",p);if(o->owner){struct StSlot*s=st_slot(o->owner);if(s->object!=o||s->borrow)st_fail("free owner mismatch",p);s->object=NULL;}st_drop(o);}
void clyth_static_end_call_array(void **slots,uint64_t n){for(uint64_t i=0;i<n;i++)clyth_static_end_borrow(&slots[i]);}

/* Explicit sharing fallback for audited types which can cross independent
 * retained domains. Existing MECC adopts the still-live allocation once; no
 * existing estate runtime representation or destructor protocol is changed. */
typedef struct ClythEstate ClythEstate;
ClythEstate *clyth_estate_create(void);
void *clyth_estate_adopt(ClythEstate*,void*,bool,void(*)(void*));
void clyth_estate_release(ClythEstate*);
static void st_promote(struct StObject *o){
 if(o->state!=1||!o->borrows)st_fail("invalid dynamic fallback",o->ptr);
 o->state=4;o->owner=NULL;ClythEstate*e=clyth_estate_create();clyth_estate_adopt(e,o->ptr,false,o->destroy);
 for(size_t i=0;i<st_slot_count;i++){struct StSlot*s=&st_slots[i];if(s->object!=o)continue;estate_fallback_store(s->internal?o->ptr:NULL,s->slot,o->ptr);s->borrow=false;s->internal=false;}
 o->borrows=0;++st_promoted;clyth_estate_release(e);
}
void clyth_static_allow_shared(void *p){struct StObject*o=st_find(p);if(o)o->may_share=true;}
static bool st_movable(struct StObject*o){for(unsigned depth=0;depth<32;depth++){if(!o->owner)return true;struct StSlot*s=st_slot(o->owner);if(s->dead_borrow||s->kind==1||s->kind==3||s->kind==4)return true;o=st_probe(s->container);if(!o)return false;}return false;}
void clyth_static_assign(void *owner,void *slot,void *p,void *custody,int kind){
 struct StObject*next=st_probe(p);if(!next){clyth_static_hybrid_store(owner,slot,p,custody);return;}
 if(next->state!=1)st_fail("publication after static transfer/destruction",p);
 struct StSlot*s=st_slot(slot);if(s->object==next&&next->owner==slot)return;
 bool move=st_movable(next);struct StObject*old=st_take_owned(s);
 if(move){if(next->owner){struct StSlot*from=st_slot(next->owner);if(from->object!=next||from->borrow)st_fail("move lineage mismatch",p);if(from->kind==4){from->transferred_generation=next->generation;from->object=NULL;}else if(from->dead_borrow){from->object=NULL;}else{from->borrow=true;++next->borrows;}}s->object=next;s->borrow=false;s->dead_borrow=false;s->kind=kind;s->container=owner;next->owner=slot;++st_moves;}
 else{clyth_static_borrow(slot,p);s->kind=kind;s->container=owner;}
 estate_fallback_store(st_probe(owner)?NULL:owner,slot,NULL);if(old)st_drop(old);
}
void clyth_static_acquire_temporary(void *slot,void *p){struct StObject*o=st_probe(p);if(!o||o->owner)return;if(o->state!=1)st_fail("temporary captures dead generation",p);struct StSlot*s=st_slot(slot);if(s->object)st_fail("temporary slot occupied",p);s->object=o;s->kind=5;s->dead_borrow=true;o->owner=slot;++st_moves;}
void clyth_static_forward_temporary(void *slot,void *p){struct StSlot*s=st_slot(slot);if(s->object&&s->object->owner==slot&&s->object->ptr==p)clyth_static_return(p);}
