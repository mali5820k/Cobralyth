#ifndef CLYTH_OG_RUNTIME_H
#define CLYTH_OG_RUNTIME_H
#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>
#ifdef __cplusplus
extern "C" {
#endif
/* These opaque records exist ONLY for unresolved dynamic lifetimes. Core-erased
 * OwnerSocket/BorrowSocket relationships must not call this interface. */
typedef struct OGRegion OGRegion;
typedef struct OGGuard OGGuard;
typedef void (*OGDestructor)(void *);
typedef OGRegion ClythEstate;
typedef struct OGRuntimeStats { uint64_t regions_created, entities_created,
 entities_destroyed, guards_created, guards_ended, moves, promotions, splits,
 static_entities, static_borrows, metadata_reads, metadata_mutations, metadata_operations, cleanup_drains, cleanup_regions_visited, open_regions, closing_regions, external_root_guards, cross_region_guards, closing_cross_region_guards, live_entities, live_regions, live_guards; } OGRuntimeStats;
OGRegion *og_region_create(OGRegion *parent);
void og_region_close(OGRegion *region);
bool og_region_reparent(OGRegion *region,OGRegion *destination_parent);
void *og_entity_create(OGRegion *owner,void *pointer,OGDestructor destroy);
bool og_entity_move(void *pointer,OGRegion *destination);
bool og_entity_promote(void *pointer,OGRegion *destination);
OGRegion *og_entity_split(void *pointer,OGRegion *destination_parent);
OGGuard *og_borrow_begin(void *pointer,bool cross_thread);
void og_borrow_end(OGGuard *guard);
void og_entity_retire(void *pointer);
void og_bind_borrow(void *source_owner,void *slot,void *target);
void og_move_to_slot(void *owner,void *slot,void *target);
void *og_target(void *slot);
void og_clear_slot(void *slot);
int og_runtime_check(void);
OGRuntimeStats og_runtime_stats(void);
void og_runtime_report(void);
void og_static_entity_event(void);
void og_static_borrow_event(void);
/* Transitional lowering ABI. Independently implemented OG borrows and unique
 * region ownership, NOT calls into or reference-counted MECC 1.x. */
ClythEstate *clyth_estate_create(void);
void clyth_estate_acquire(ClythEstate *region);
void clyth_estate_release(ClythEstate *region);
ClythEstate *clyth_estate_of(void *pointer);
void *clyth_estate_adopt(ClythEstate *,void *,bool,OGDestructor);
void clyth_estate_finish_construction(void *,OGDestructor);
void clyth_estate_store(void *,void *,void *);
void *clyth_estate_target(void *);
void clyth_estate_copy(void *,void *,void *);
void clyth_estate_copy_init(void *,void *,void *);
void clyth_estate_clear_range(void **,size_t);
void clyth_estate_free(void *);
void *clyth_estate_foreign_acquire(void *);
void clyth_estate_foreign_release(void *);
#ifdef __cplusplus
}
#endif
#endif
