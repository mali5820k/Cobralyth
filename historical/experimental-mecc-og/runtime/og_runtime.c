/* MECC OG dynamic EC guard runtime. Independently implemented for Clyth.
 * Exactly one owner per entity: a region or an exact owning field/slot.
 * Every other relationship is an explicit borrow obligation. No RC, owner
 * counts, aggregate borrow counts, graph tracing, or MECC1.x delegation.
 * Static solved entities NEVER register here. */
#define CLYTH_MECC_OG_RUNTIME 1
#include "og_runtime.h"
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#ifndef CLYTH_OG_THREADS
#define CLYTH_OG_THREADS 0
#endif
#if CLYTH_OG_THREADS
#include <pthread.h>
static pthread_mutex_t og_mutex=PTHREAD_MUTEX_INITIALIZER;
static pthread_cond_t og_changed=PTHREAD_COND_INITIALIZER;
static _Thread_local bool og_locked;
static bool og_enter(void){if(og_locked)return false;pthread_mutex_lock(&og_mutex);og_locked=true;return true;}
static void og_leave(bool entered){if(entered){og_locked=false;pthread_mutex_unlock(&og_mutex);}}
static void og_suspend(void){og_locked=false;pthread_mutex_unlock(&og_mutex);}
static void og_resume(void){pthread_mutex_lock(&og_mutex);og_locked=true;}
#else
static bool og_enter(void){return false;}
static void og_leave(bool entered){(void)entered;}
static void og_suspend(void){}
static void og_resume(void){}
#endif
#define OG_BUCKETS 8192u
typedef struct OGEntity OGEntity;
typedef struct OGSlot OGSlot;
struct OGRegion {OGRegion *parent,*next,*prev;OGEntity *members;
 bool creator_open,closing,callback,waiter;uint64_t generation;};
struct OGEntity {void *pointer;OGDestructor destroy;OGRegion *region;
 OGEntity *region_next,*region_prev,*hash_next,*hash_prev;
 OGEntity *owner,*children,*sibling_next,*sibling_prev;OGSlot *owner_slot;
 OGGuard *incoming,*outgoing;bool retired,destroying,destructor_done;uint64_t generation;};
struct OGGuard {OGEntity *target,*source;void *slot;bool foreign;
 OGGuard *target_next,*target_prev,*source_next,*source_prev,*hash_next,*hash_prev;
 uintptr_t token;};
struct OGSlot {void *address;OGEntity *target,*source;OGGuard *borrow;
 OGSlot *hash_next,*hash_prev;bool owns;};
static OGEntity *og_entities[OG_BUCKETS];
static OGSlot *og_slots[OG_BUCKETS];
static OGGuard *og_guards[OG_BUCKETS];
static OGRegion *og_regions;
static bool og_rescan;
static uint64_t og_generation=1;
static uintptr_t og_token=1;
static uint64_t og_next_generation(void){if(og_generation==UINT64_MAX){fprintf(stderr,"MECC_OG_ASSERT generation identity exhausted\n");abort();}return og_generation++;}
static bool og_draining,og_report_installed;
static OGRuntimeStats og_events;
static void og_fail(const char *reason){fprintf(stderr,"MECC_OG_ASSERT %s\n",reason);abort();}
static void *og_allocate(size_t bytes){void *p=calloc(1,bytes);if(!p)og_fail("metadata allocation failed");return p;}
static size_t og_bucket(const void *p){uintptr_t v=(uintptr_t)p;v^=v>>17;v*=UINT64_C(0x9e3779b97f4a7c15);return (v>>12)&(OG_BUCKETS-1);}
static OGEntity *og_find(void *p){++og_events.metadata_reads;if(!p)return NULL;for(OGEntity *e=og_entities[og_bucket(p)];e;e=e->hash_next)if(e->pointer==p)return e;return NULL;}
static OGSlot *og_slot(void *p){++og_events.metadata_reads;if(!p)return NULL;for(OGSlot *s=og_slots[og_bucket(p)];s;s=s->hash_next)if(s->address==p)return s;return NULL;}
static bool og_region_known_unmetered(OGRegion *p){for(OGRegion *r=og_regions;r;r=r->next)if(r==p)return true;return false;}
static bool og_region_known(OGRegion *p){++og_events.metadata_reads;return og_region_known_unmetered(p);}
static bool og_descendant(OGEntity *e,OGEntity *ancestor){for(;e;e=e->owner)if(e==ancestor)return true;return false;}
/* A reentrant cleanup-enabling event requires a fresh canonical scan even
 * when a destructor published its receiver and freed no storage this pass. */
static void og_schedule(OGRegion *r){(void)r;if(og_draining)og_rescan=true;}
static bool og_retired_ancestor(OGEntity *e){for(;e;e=e->owner)if(e->retired)return true;return false;}
static void og_drain(void);
static void og_guard_remove(OGGuard *g){
 OGEntity *t=g->target,*o=g->source;
 if(t->region->closing||og_retired_ancestor(t))og_schedule(t->region);
 if(g->target_prev)g->target_prev->target_next=g->target_next;else t->incoming=g->target_next;
 if(g->target_next)g->target_next->target_prev=g->target_prev;
 if(o){if(g->source_prev)g->source_prev->source_next=g->source_next;else o->outgoing=g->source_next;if(g->source_next)g->source_next->source_prev=g->source_prev;}
 size_t h=og_bucket((void*)g->token);if(g->hash_prev)g->hash_prev->hash_next=g->hash_next;else og_guards[h]=g->hash_next;if(g->hash_next)g->hash_next->hash_prev=g->hash_prev;
 ++og_events.guards_ended;++og_events.metadata_mutations;free(g);
#if CLYTH_OG_THREADS
 pthread_cond_broadcast(&og_changed);
#endif
}
static OGGuard *og_guard_create(OGEntity *target,OGEntity *source,void *slot,bool foreign){
 if(!target||(target->destroying&&!target->region->callback))og_fail("borrow of retiring generation");
 if(og_token>UINTPTR_MAX-2)og_fail("guard identity exhausted");
 OGGuard *g=og_allocate(sizeof(*g));g->target=target;g->source=source;g->slot=slot;g->foreign=foreign;g->token=(og_token+=2);
 g->target_next=target->incoming;if(g->target_next)g->target_next->target_prev=g;target->incoming=g;
 if(source){g->source_next=source->outgoing;if(g->source_next)g->source_next->source_prev=g;source->outgoing=g;}
 size_t h=og_bucket((void*)g->token);g->hash_next=og_guards[h];if(g->hash_next)g->hash_next->hash_prev=g;og_guards[h]=g;
 ++og_events.guards_created;++og_events.metadata_mutations;return g;
}
static void og_slot_unindex(OGSlot *s){size_t h=og_bucket(s->address);if(s->hash_prev)s->hash_prev->hash_next=s->hash_next;else og_slots[h]=s->hash_next;if(s->hash_next)s->hash_next->hash_prev=s->hash_prev;}
static void og_unlink_owner(OGEntity *e){
 if(e->owner){if(e->sibling_prev)e->sibling_prev->sibling_next=e->sibling_next;else e->owner->children=e->sibling_next;if(e->sibling_next)e->sibling_next->sibling_prev=e->sibling_prev;}
 e->owner=NULL;e->sibling_next=e->sibling_prev=NULL;
}
static void og_clear_binding(OGSlot *s){
 OGEntity *retire=s->owns?s->target:NULL;
 if(s->borrow)og_guard_remove(s->borrow);
 if(retire&&retire->owner_slot==s)retire->owner_slot=NULL;
 og_slot_unindex(s);free(s);
 if(retire){retire->retired=true;og_schedule(retire->region);}
}
static void og_region_unlink_entity(OGEntity *e){if(e->region_prev)e->region_prev->region_next=e->region_next;else e->region->members=e->region_next;if(e->region_next)e->region_next->region_prev=e->region_prev;}
static void og_region_link_entity(OGEntity *e,OGRegion *region){e->region=region;e->region_prev=NULL;e->region_next=region->members;if(e->region_next)e->region_next->region_prev=e;region->members=e;}
static void og_rehome(OGEntity *e,OGRegion *region){
 OGRegion *old=e->region;og_region_unlink_entity(e);og_region_link_entity(e,region);if(old->closing)og_schedule(old);
 for(OGEntity *c=e->children;c;c=c->sibling_next)og_rehome(c,region);
}
static bool og_external_region_guard(OGRegion *r,bool foreign_only){
 for(OGEntity *e=r->members;e;e=e->region_next)for(OGGuard *g=e->incoming;g;g=g->target_next)
  if((!foreign_only||g->foreign)&&(!g->source||g->source->region!=r||g->foreign))return true;
 return false;
}
#if CLYTH_OG_THREADS
static void og_waiter_tree(OGRegion *root,bool wait){root->waiter=wait;for(OGRegion *r=og_regions;r;r=r->next)if(r->parent==root)og_waiter_tree(r,wait);}
static bool og_foreign_descendant_guard(OGRegion *root){
 if(og_external_region_guard(root,true))return true;
 for(OGRegion *r=og_regions;r;r=r->next)if(r->parent==root&&og_foreign_descendant_guard(r))return true;
 return false;
}
#endif
static void og_close_region_tree(OGRegion *root){
 root->creator_open=false;root->closing=true;og_schedule(root);
 for(OGRegion *r=og_regions;r;r=r->next)if(r->parent==root)og_close_region_tree(r);
}
static bool og_region_has_children(OGRegion *parent){for(OGRegion *r=og_regions;r;r=r->next)if(r->parent==parent)return true;return false;}
static bool og_external_subtree_guard_at(OGEntity *e,OGEntity *root){
 for(OGGuard *g=e->incoming;g;g=g->target_next)if(!g->source||!og_descendant(g->source,root))return true;
 for(OGEntity *c=e->children;c;c=c->sibling_next)if(og_external_subtree_guard_at(c,root))return true;
 return false;
}
static bool og_external_subtree_guard(OGEntity *root){return og_external_subtree_guard_at(root,root);}
static void og_end_outgoing(OGEntity *e){
 while(e->outgoing){OGGuard *g=e->outgoing;OGSlot *s=g->slot?og_slot(g->slot):NULL;if(s&&s->borrow==g){s->borrow=NULL;og_slot_unindex(s);free(s);}og_guard_remove(g);}
}
static void og_prepare_subtree(OGEntity *e){
 if(!e->destructor_done){e->destructor_done=true;e->destroying=true;
  if(e->destroy){OGRegion *r=e->region;r->callback=true;OGDestructor d=e->destroy;void *p=e->pointer;og_suspend();d(p);og_resume();r->callback=false;}
  e->destroying=false;
 }
 for(OGEntity *c=e->children;c;c=c->sibling_next)og_prepare_subtree(c);
}
static void og_end_subtree(OGEntity *e){og_end_outgoing(e);for(OGEntity *c=e->children;c;c=c->sibling_next)og_end_subtree(c);}
static bool og_destroy(OGEntity *e){
 if(e->destroying)return false;
 og_prepare_subtree(e);
 /* Publication may extend this same singular owner's obligation. No receiver
  * destructor is run twice when the external borrow eventually ends. */
 if(og_external_subtree_guard(e))return false;
 og_end_subtree(e);e->destroying=true;
 while(e->children){OGEntity *child=e->children;child->retired=true;og_destroy(child);if(e->children==child){e->destroying=false;return false;}}
 while(e->incoming){OGGuard *g=e->incoming;OGSlot *s=g->slot?og_slot(g->slot):NULL;if(s&&s->borrow==g){s->borrow=NULL;og_slot_unindex(s);free(s);}og_guard_remove(g);}
 if(e->owner_slot){OGSlot *s=e->owner_slot;e->owner_slot=NULL;og_slot_unindex(s);free(s);}
 og_unlink_owner(e);og_region_unlink_entity(e);
 size_t h=og_bucket(e->pointer);if(e->hash_prev)e->hash_prev->hash_next=e->hash_next;else og_entities[h]=e->hash_next;if(e->hash_next)e->hash_next->hash_prev=e->hash_prev;
 free(e->pointer);free(e);++og_events.entities_destroyed;++og_events.metadata_mutations;return true;
}
/* Close a region in two phases: all user destructors run while internal
 * borrows still point at live storage; then their outgoing obligations end.
 * Publication during a destructor leaves the unique region owner pending. */
static bool og_prepare_region(OGRegion *r){
 for(OGEntity *e=r->members;e;e=e->region_next)if(!e->owner&&e->owner_slot)return false;
 for(;;){OGEntity *pending=NULL;for(OGEntity *e=r->members;e;e=e->region_next)if(!e->destructor_done&&(e->owner||!e->owner_slot)){pending=e;break;}
  if(!pending){break;}pending->destructor_done=true;pending->destroying=true;
  if(pending->destroy){r->callback=true;OGDestructor d=pending->destroy;void *p=pending->pointer;og_suspend();d(p);og_resume();r->callback=false;}
  pending->destroying=false;
 }
 if(og_external_region_guard(r,false))return false;
 for(OGEntity *e=r->members;e;e=e->region_next)while(e->outgoing){OGGuard *g=e->outgoing;OGSlot *slot=g->slot?og_slot(g->slot):NULL;if(slot&&slot->borrow==g){og_slot_unindex(slot);free(slot);}og_guard_remove(g);}
 return true;
}
static void og_drain(void){
 if(og_draining){return;}og_draining=true;++og_events.cleanup_drains;bool progress=true;
 while(progress||og_rescan){progress=false;og_rescan=false;
  for(OGRegion *r=og_regions;r;r=r->next){
   ++og_events.cleanup_regions_visited;
   if(r->callback||r->waiter)continue;
   bool closing=r->closing&&!r->creator_open&&!og_external_region_guard(r,false);
   if(closing)closing=og_prepare_region(r);
   for(OGEntity *e=r->members;e;){OGEntity *next=e->region_next;
    if(((!e->owner&&!e->owner_slot&&closing)||e->retired)&&!og_external_subtree_guard(e)){if(og_destroy(e)){progress=true;break;}}e=next;
   }
   if(progress)break;
   if(r->closing&&!r->creator_open&&!r->members&&!og_region_has_children(r)){
    if(r->prev)r->prev->next=r->next;else og_regions=r->next;if(r->next)r->next->prev=r->prev;
    free(r);progress=true;break;
   }
  }
 }
 og_draining=false;
}
static void og_final_report(void){
 if(getenv("CLYTH_OG_AUDIT"))og_runtime_report();
}
OGRegion *og_region_create(OGRegion *parent){
 bool entered=og_enter();if(parent&&(!og_region_known(parent)||parent->closing))og_fail("unknown region parent");
 OGRegion *r=og_allocate(sizeof(*r));r->parent=parent;r->creator_open=true;r->generation=og_next_generation();r->next=og_regions;if(r->next)r->next->prev=r;og_regions=r;++og_events.regions_created;++og_events.metadata_mutations;
 if(!og_report_installed){atexit(og_final_report);og_report_installed=true;}og_leave(entered);return r;
}
void og_region_close(OGRegion *r){
 if(!r){return;}bool entered=og_enter();if(!og_region_known(r)||!r->creator_open)og_fail("duplicate/unknown region close");og_close_region_tree(r);
#if CLYTH_OG_THREADS
 og_waiter_tree(r,true);while(og_foreign_descendant_guard(r)){og_locked=false;pthread_cond_wait(&og_changed,&og_mutex);og_locked=true;}og_waiter_tree(r,false);
#endif
 og_drain();og_leave(entered);
}
bool og_region_reparent(OGRegion *r,OGRegion *parent){
 bool entered=og_enter();if(!og_region_known(r)||r->closing||(parent&&(!og_region_known(parent)||parent->closing))){og_leave(entered);return false;}
 for(OGRegion *p=parent;p;p=p->parent)if(p==r){og_leave(entered);return false;}
 r->parent=parent;++og_events.promotions;++og_events.metadata_mutations;og_leave(entered);return true;
}
void *og_entity_create(OGRegion *r,void *pointer,OGDestructor destroy){
 bool entered=og_enter();if(!pointer||!og_region_known(r)||og_find(pointer)||(!r->creator_open&&!r->callback&&!og_external_region_guard(r,false)))og_fail("invalid entity construction");
 OGEntity *e=og_allocate(sizeof(*e));e->pointer=pointer;e->destroy=destroy;e->generation=og_next_generation();og_region_link_entity(e,r);size_t h=og_bucket(pointer);e->hash_next=og_entities[h];if(e->hash_next)e->hash_next->hash_prev=e;og_entities[h]=e;++og_events.entities_created;++og_events.metadata_mutations;og_leave(entered);return pointer;
}
bool og_entity_move(void *pointer,OGRegion *destination){
 bool entered=og_enter();OGEntity *e=og_find(pointer);if(!e||e->destroying||!og_region_known(destination)||destination->closing){og_leave(entered);return false;}
 if(e->owner_slot){OGSlot *old=e->owner_slot;e->owner_slot=NULL;old->owns=false;old->borrow=og_guard_create(e,old->source,old->address,false);}
 og_unlink_owner(e);og_rehome(e,destination);e->retired=false;++og_events.moves;++og_events.metadata_mutations;og_drain();og_leave(entered);return true;
}
bool og_entity_promote(void *p,OGRegion *r){bool moved=og_entity_move(p,r);if(moved){bool entered=og_enter();++og_events.promotions;og_leave(entered);}return moved;}
OGRegion *og_entity_split(void *p,OGRegion *parent){OGRegion *r=og_region_create(parent);if(!og_entity_move(p,r)){og_region_close(r);return NULL;}bool entered=og_enter();++og_events.splits;og_leave(entered);return r;}
OGGuard *og_borrow_begin(void *p,bool cross_thread){
 bool entered=og_enter();OGEntity *e=og_find(p);if(!e)og_fail("dynamic guard requires a dynamic entity");
#if !CLYTH_OG_THREADS
 if(cross_thread)og_fail("cross-thread guard requires threaded OG runtime");
#endif
 OGGuard *g=og_guard_create(e,NULL,NULL,cross_thread);OGGuard *token=(OGGuard*)g->token;og_leave(entered);return token;
}
void og_borrow_end(OGGuard *token){
 if(!token){return;}bool entered=og_enter();++og_events.metadata_reads;OGGuard *g=og_guards[og_bucket(token)];while(g&&g->token!=(uintptr_t)token)g=g->hash_next;if(!g)og_fail("unknown/ended borrow token");og_guard_remove(g);og_drain();og_leave(entered);
}
void og_entity_retire(void *pointer){bool entered=og_enter();OGEntity *e=og_find(pointer);if(!e||e->destroying)og_fail("retirement of non-live entity");e->retired=true;og_schedule(e->region);og_drain();og_leave(entered);}
static OGSlot *og_new_slot(void *slot,OGEntity *source,OGEntity *target){OGSlot *s=og_allocate(sizeof(*s));s->address=slot;s->source=source;s->target=target;size_t h=og_bucket(slot);s->hash_next=og_slots[h];if(s->hash_next)s->hash_next->hash_prev=s;og_slots[h]=s;return s;}
void og_bind_borrow(void *owner,void *slot,void *target){
 if(!slot){og_fail("null borrow slot");}bool entered=og_enter();OGEntity *o=owner?og_find(owner):NULL,*t=target?og_find(target):NULL;if((owner&&!o)||(target&&!t)||t&&t->destroying&&!t->region->callback)og_fail("invalid borrow publication");OGSlot *old=og_slot(slot);if(old&&!old->owns&&old->source==o&&old->target==t){og_leave(entered);return;}
 OGGuard *guard=t?og_guard_create(t,o,slot,false):NULL;
 if(old){og_clear_binding(old);}if(t){OGSlot *s=og_new_slot(slot,o,t);s->borrow=guard;}
 ++og_events.metadata_mutations;if(old){og_drain();}og_leave(entered);
}
void og_move_to_slot(void *owner,void *slot,void *target){
 if(!slot){og_fail("null owner slot");}bool entered=og_enter();OGEntity *o=owner?og_find(owner):NULL,*t=target?og_find(target):NULL;
 if((owner&&!o)||(target&&!t)||o&&o->destroying||t&&t->destroying)og_fail("invalid ownership move");
 if(o&&t&&og_descendant(o,t))og_fail("ownership cycle");
 OGSlot *old=og_slot(slot);if(old&&old->owns&&old->source==o&&old->target==t){og_leave(entered);return;}
 if(t&&t->owner_slot){OGSlot *from=t->owner_slot;t->owner_slot=NULL;from->owns=false;from->borrow=og_guard_create(t,from->source,from->address,false);}
 if(old){og_clear_binding(old);}
 if(t){og_unlink_owner(t);if(o){t->owner=o;t->sibling_next=o->children;if(t->sibling_next)t->sibling_next->sibling_prev=t;o->children=t;if(t->region!=o->region)og_rehome(t,o->region);}else{
   /* An external owning slot takes the minimal owned subtree, not the whole
    * originating region. The slot is this region's singular cleanup authority. */
   OGRegion *slot_region=og_region_create(NULL);og_rehome(t,slot_region);slot_region->creator_open=false;slot_region->closing=true;++og_events.splits;
  }OGSlot *s=og_new_slot(slot,o,t);s->owns=true;t->owner_slot=s;t->retired=false;++og_events.moves;}
 ++og_events.metadata_mutations;og_drain();og_leave(entered);
}
void *og_target(void *slot){bool entered=og_enter();OGSlot *s=og_slot(slot);void *p=s?s->target->pointer:NULL;og_leave(entered);return p;}
void og_clear_slot(void *slot){og_bind_borrow(NULL,slot,NULL);}
int og_runtime_check(void){
 bool entered=og_enter();int valid=1;
 for(size_t h=0;h<OG_BUCKETS;h++)for(OGEntity *e=og_entities[h];e;e=e->hash_next){
  if(!e->region||!og_region_known_unmetered(e->region)||e->owner&&e->owner->region!=e->region)valid=0;
  bool found=false;for(OGEntity *m=e->region->members;m;m=m->region_next)if(m==e){if(found)valid=0;found=true;}if(!found)valid=0;
  if(e->owner){found=false;for(OGEntity *m=e->owner->children;m;m=m->sibling_next)if(m==e){if(found)valid=0;found=true;}if(!found)valid=0;}
  for(OGGuard *g=e->incoming;g;g=g->target_next)if(g->target!=e)valid=0;
  if(e->owner_slot&&(!e->owner_slot->owns||e->owner_slot->target!=e))valid=0;
 }
 og_leave(entered);return valid;
}
OGRuntimeStats og_runtime_stats(void){
 bool entered=og_enter();OGRuntimeStats s=og_events;s.metadata_operations=s.metadata_reads+s.metadata_mutations;
 for(OGRegion *r=og_regions;r;r=r->next){++s.live_regions;if(r->closing)++s.closing_regions;else ++s.open_regions;}
 for(size_t h=0;h<OG_BUCKETS;h++){for(OGEntity *e=og_entities[h];e;e=e->hash_next)++s.live_entities;for(OGGuard *g=og_guards[h];g;g=g->hash_next){++s.live_guards;if(!g->source)++s.external_root_guards;else if(g->source->region!=g->target->region){++s.cross_region_guards;if(g->source->region->closing&&g->target->region->closing)++s.closing_cross_region_guards;}}}
 og_leave(entered);return s;
}
void og_static_entity_event(void){bool entered=og_enter();++og_events.static_entities;og_leave(entered);}
void og_static_borrow_event(void){bool entered=og_enter();++og_events.static_borrows;og_leave(entered);}
void og_runtime_report(void){
 OGRuntimeStats s=og_runtime_stats();if(!og_runtime_check())og_fail("owner invariant");
 fprintf(stderr,"OG_AUDIT {\"liveEntities\":%llu,\"liveRegions\":%llu,\"dynamicGuards\":%llu,\"regionsCreated\":%llu,\"entitiesCreated\":%llu,\"entitiesDestroyed\":%llu,\"guardsCreated\":%llu,\"guardsEnded\":%llu,\"staticEntities\":%llu,\"staticBorrows\":%llu,\"moves\":%llu,\"promotions\":%llu,\"splits\":%llu,\"metadataReads\":%llu,\"metadataMutations\":%llu,\"metadataOperations\":%llu,\"cleanupDrains\":%llu,\"cleanupRegionsVisited\":%llu,\"openRegions\":%llu,\"closingRegions\":%llu,\"externalRootGuards\":%llu,\"crossRegionGuards\":%llu,\"closingCrossRegionGuards\":%llu}\n",(unsigned long long)s.live_entities,(unsigned long long)s.live_regions,(unsigned long long)s.live_guards,(unsigned long long)s.regions_created,(unsigned long long)s.entities_created,(unsigned long long)s.entities_destroyed,(unsigned long long)s.guards_created,(unsigned long long)s.guards_ended,(unsigned long long)s.static_entities,(unsigned long long)s.static_borrows,(unsigned long long)s.moves,(unsigned long long)s.promotions,(unsigned long long)s.splits,(unsigned long long)s.metadata_reads,(unsigned long long)s.metadata_mutations,(unsigned long long)s.metadata_operations,(unsigned long long)s.cleanup_drains,(unsigned long long)s.cleanup_regions_visited,(unsigned long long)s.open_regions,(unsigned long long)s.closing_regions,(unsigned long long)s.external_root_guards,(unsigned long long)s.cross_region_guards,(unsigned long long)s.closing_cross_region_guards);
}
/* Independent legacy-symbol adapter. Region creation carries exactly one
 * cleanup authority. Duplicating that authority through the old acquire ABI
 * has no explicit borrow endpoint and is deliberately unsupported. */
ClythEstate *clyth_estate_create(void){return og_region_create(NULL);}
void clyth_estate_acquire(ClythEstate *r){(void)r;og_fail("unresolved legacy acquire has no borrow endpoint");}
void clyth_estate_release(ClythEstate *r){og_region_close(r);}
ClythEstate *clyth_estate_of(void *p){bool entered=og_enter();OGEntity *e=og_find(p);ClythEstate *r=e?e->region:NULL;og_leave(entered);return r;}
void *clyth_estate_adopt(ClythEstate *r,void *p,bool compactable,OGDestructor d){(void)compactable;return og_entity_create(r,p,d);}
void clyth_estate_finish_construction(void *p,OGDestructor d){bool entered=og_enter();OGEntity *e=og_find(p);if(!e||e->destroy||e->destroying)og_fail("invalid construction completion");e->destroy=d;og_leave(entered);}
void clyth_estate_store(void *o,void *s,void *t){og_bind_borrow(o,s,t);}
void *clyth_estate_target(void *s){return og_target(s);}
void clyth_estate_copy(void *o,void *d,void *s){bool entered=og_enter();OGSlot *source=og_slot(s);void *target=source?source->target->pointer:NULL;og_bind_borrow(o,d,target);og_leave(entered);}
void clyth_estate_copy_init(void *o,void *d,void *s){clyth_estate_copy(o,d,s);}
void clyth_estate_clear_range(void **s,size_t n){for(size_t i=0;i<n;i++)og_clear_slot(&s[i]);}
void clyth_estate_free(void *p){og_entity_retire(p);}
void *clyth_estate_foreign_acquire(void *p){bool entered=og_enter();OGEntity *e=og_find(p);if(!e){og_leave(entered);return NULL;}OGGuard *g=og_guard_create(e,NULL,NULL,true);void *token=(void*)g->token;og_leave(entered);return token;}
void clyth_estate_foreign_release(void *p){og_borrow_end((OGGuard*)p);}
