#include "../../runtime/og_runtime.h"
#include <assert.h>
#include <stdlib.h>
#include <stdio.h>
#include <string.h>
#if CLYTH_OG_THREADS
#include <pthread.h>
#include <unistd.h>
#endif
static int drops;
static void drop(void *p){(void)p;++drops;}
static void *entity(OGRegion *r){return og_entity_create(r,calloc(1,16),drop);}
static void clean(void){OGRuntimeStats s=og_runtime_stats();assert(og_runtime_check());assert(!s.live_entities&&!s.live_regions&&!s.live_guards);}
static void accounting(void){OGRegion *r=og_region_create(NULL);void *p=entity(r),*slot=NULL;og_bind_borrow(NULL,&slot,p);OGRuntimeStats before=og_runtime_stats();assert(og_target(&slot)==p);assert(clyth_estate_of(p)==r);OGRuntimeStats after=og_runtime_stats();assert(after.metadata_reads==before.metadata_reads+2);assert(after.metadata_operations==after.metadata_reads+after.metadata_mutations);og_clear_slot(&slot);assert(!og_target(&slot));og_region_close(r);clean();}
static void effect_draining(void){OGRegion *r=og_region_create(NULL);void *p=entity(r),*slots[1000]={0};OGRuntimeStats before=og_runtime_stats();for(int i=0;i<1000;i++)og_bind_borrow(NULL,&slots[i],p);OGRuntimeStats after=og_runtime_stats();assert(after.cleanup_drains==before.cleanup_drains);assert(after.cleanup_regions_visited==before.cleanup_regions_visited);for(int i=0;i<1000;i++)og_clear_slot(&slots[i]);og_region_close(r);clean();}
static void basic(void){OGRegion *r=og_region_create(NULL);void *p=entity(r);OGGuard *g=og_borrow_begin(p,false);int n=drops;og_region_close(r);assert(drops==n);og_borrow_end(g);assert(drops==n+1);clean();}
static void move_split(void){OGRegion *r=og_region_create(NULL);void *a=entity(r);entity(r);OGRegion *s=og_entity_split(a,NULL);int n=drops;og_region_close(r);assert(drops==n+1);og_region_close(s);assert(drops==n+2);clean();}
static void nested_region(void){OGRegion *parent=og_region_create(NULL),*child=og_region_create(parent);entity(parent);void *p=entity(child);OGGuard *g=og_borrow_begin(p,false);int n=drops;og_region_close(parent);assert(drops==n+1);og_borrow_end(g);assert(drops==n+2);clean();parent=og_region_create(NULL);child=og_region_create(parent);entity(child);og_region_close(child);entity(parent);og_region_close(parent);clean();parent=og_region_create(NULL);OGRegion *source=og_region_create(NULL);p=entity(source);entity(source);OGRegion *part=og_entity_split(p,parent);assert(part);n=drops;og_region_close(source);assert(drops==n+1);og_region_close(parent);assert(drops==n+2);clean();}
static void region_reparent(void){OGRegion *a=og_region_create(NULL),*b=og_region_create(NULL),*c=og_region_create(a);entity(a);entity(c);assert(og_region_reparent(c,b));assert(!og_region_reparent(b,c));int n=drops;og_region_close(a);assert(drops==n+1);og_region_close(b);assert(drops==n+2);clean();}
static void replacement(void){OGRegion *r=og_region_create(NULL);void *p=entity(r),*a=entity(r),*b=entity(r);void *slot=NULL;og_move_to_slot(p,&slot,a);OGGuard *old=og_borrow_begin(a,false);int n=drops;og_move_to_slot(p,&slot,b);assert(drops==n);og_borrow_end(old);assert(drops==n+1);og_region_close(r);assert(drops==n+3);clean();}
static void cycle(void){OGRegion *r=og_region_create(NULL);void *a=entity(r),*b=entity(r);void *ab=NULL,*ba=NULL;og_bind_borrow(a,&ab,b);og_bind_borrow(b,&ba,a);int n=drops;og_region_close(r);assert(drops==n+2);clean();}
static void unresolved_cross_region_cycle(void){OGRegion *ra=og_region_create(NULL),*rb=og_region_create(NULL);void *a=entity(ra),*b=entity(rb),*ab=NULL,*ba=NULL;og_bind_borrow(a,&ab,b);og_bind_borrow(b,&ba,a);og_region_close(ra);og_region_close(rb);OGRuntimeStats s=og_runtime_stats();assert(s.live_entities==2&&s.closing_regions==2&&s.closing_cross_region_guards==2&&!s.external_root_guards);og_clear_slot(&ab);clean();}
static void subtree_cycle(void){OGRegion *r=og_region_create(NULL);void *p=entity(r),*a=entity(r),*b=entity(r);void *sa=NULL,*sb=NULL,*ab=NULL,*ba=NULL;og_move_to_slot(p,&sa,a);og_move_to_slot(p,&sb,b);og_bind_borrow(a,&ab,b);og_bind_borrow(b,&ba,a);int n=drops;og_entity_retire(p);assert(drops==n+3);og_region_close(r);clean();}
static OGGuard *published;static void publish(void *p){++drops;published=og_borrow_begin(p,false);}
static void publication(void){OGRegion *r=og_region_create(NULL);og_entity_create(r,calloc(1,8),publish);int n=drops;og_region_close(r);assert(drops==n+1);assert(og_runtime_stats().live_entities==1);og_borrow_end(published);assert(drops==n+1);clean();}
static void *retire_during_callback_target;static OGGuard *retire_during_callback_guard;
static void retire_during_callback(void *p){++drops;retire_during_callback_guard=og_borrow_begin(p,false);og_entity_retire(retire_during_callback_target);}
static void processing_wakeup(void){OGRegion *r=og_region_create(NULL);void *a=og_entity_create(r,calloc(1,8),retire_during_callback);retire_during_callback_target=entity(r);int n=drops;og_entity_retire(a);assert(drops==n+2);og_borrow_end(retire_during_callback_guard);og_region_close(r);clean();}
static void external_slot(void){OGRegion *r=og_region_create(NULL);void *a=entity(r),*slot=NULL;og_move_to_slot(NULL,&slot,a);int n=drops;og_region_close(r);assert(drops==n);og_clear_slot(&slot);assert(drops==n+1);clean();}
#if CLYTH_OG_THREADS
static void *release_thread(void *p){og_borrow_end(p);return NULL;}
static void threads(void){OGRegion *r=og_region_create(NULL);void *a=entity(r);OGGuard *g=og_borrow_begin(a,true);pthread_t t;assert(!pthread_create(&t,NULL,release_thread,g));og_region_close(r);assert(!pthread_join(t,NULL));clean();}
#endif
int main(int argc,char **argv){if(argc>1){OGRegion *r=og_region_create(NULL);void *p=entity(r);if(!strcmp(argv[1],"ended-guard")){OGGuard *g=og_borrow_begin(p,false);og_borrow_end(g);og_borrow_end(g);}else if(!strcmp(argv[1],"owner-cycle")){void *child=entity(r),*a=NULL,*b=NULL;og_move_to_slot(p,&a,child);og_move_to_slot(child,&b,p);}else if(!strcmp(argv[1],"legacy-acquire")){clyth_estate_acquire(r);}else return 2;return 3;}accounting();effect_draining();basic();move_split();nested_region();region_reparent();replacement();cycle();unresolved_cross_region_cycle();subtree_cycle();publication();processing_wakeup();external_slot();
#if CLYTH_OG_THREADS
threads();
#endif
puts("OG runtime PASS");return 0;}
