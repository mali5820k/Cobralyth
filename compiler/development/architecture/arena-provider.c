// SPDX-FileCopyrightText: 2026 Muhammad H. Ali
// SPDX-License-Identifier: MIT
#include <limits.h>
#include <stddef.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

typedef struct Block {
    struct Block *previous;
    int32_t start, used, capacity;
    _Alignas(void *) uint8_t bytes[];
} Block;

#ifdef CLYTH_SCOPED_STORE
typedef struct StoreDrop {
    struct StoreDrop *previous;
    void (*destroy)(void *);
} StoreDrop;
_Static_assert(_Alignof(StoreDrop) <= _Alignof(Block), "arena cleanup alignment");
#endif

typedef struct {
    Block *last;
#ifdef CLYTH_SCOPED_STORE
    StoreDrop *drops;
#endif
    int32_t end;
} Arena;

#ifdef CLYTH_STORE_AUDIT
static size_t live_bytes, peak_bytes, payload, committed, destroyed, canceled, attempted;
static void account(size_t bytes) {
    live_bytes += bytes;
    if (live_bytes > peak_bytes) peak_bytes = live_bytes;
}
#endif

#ifdef CLYTH_ARENA_PROBE
static unsigned started, reclaimed, blocks, freed, reservations, position_cells;
static void report(void) {
    fprintf(stderr, "arena acquired=%u reclaimed=%u blocks=%u freed=%u reservations=%u\n",
            started, reclaimed, blocks, freed, reservations);
#ifdef CLYTH_STORE_AUDIT
    fprintf(stderr, "store peak=%zu live=%zu payload=%zu committed=%zu destroyed=%zu refused=%zu\n",
            peak_bytes,live_bytes,payload,committed,destroyed,canceled);
#endif
    if (position_cells) fprintf(stderr, "position cells=%u\n", position_cells);
}
#endif

// This provider is linked into the arena probe only. Reuse the experimental
// native acquire/release pair to exercise existing owning-resource lowering.
int32_t *acquireDMARegion(void) {
#ifdef CLYTH_ARENA_PROBE
    if (!started && atexit(report)) return NULL;
#endif
    Arena *arena = malloc(sizeof(*arena));
    if (!arena) return NULL;
    *arena = (Arena){0};
#ifdef CLYTH_ARENA_PROBE
    started++;
#ifdef CLYTH_STORE_AUDIT
    account(sizeof(*arena));
#endif
#endif
    return (int32_t *)arena;
}

#ifdef CLYTH_ARENA_MAP_AUDIT
void clyth_arch_path_audit_before_release(void);
#endif

// The compiler selects the concrete destructor. Never inspect aliases or
// consult this list on a read. Only successfully constructed nontrivial
// records have a cleanup entry. The block stays live through the last drop.
static void finish_store(Arena *arena) {
#ifdef CLYTH_SCOPED_STORE
    while (arena->drops) {
        StoreDrop *item = arena->drops;
        arena->drops = item->previous;
        item->destroy(item + 1);
#ifdef CLYTH_STORE_AUDIT
        destroyed++;
#endif
    }
#else
    (void)arena;
#endif
}

void releaseDMARegion(int32_t *owner) {
    Arena *arena = (Arena *)owner;
    if (!arena) return;
    finish_store(arena);
#ifdef CLYTH_ARENA_MAP_AUDIT
    clyth_arch_path_audit_before_release();
#endif
    Block *block = arena->last;
    while (block) {
        Block *previous = block->previous;
#ifdef CLYTH_STORE_AUDIT
        live_bytes -= sizeof(*block)+(size_t)block->capacity;
#endif
        free(block);
#ifdef CLYTH_ARENA_PROBE
        freed++;
#endif
        block = previous;
    }
#ifdef CLYTH_STORE_AUDIT
    live_bytes -= sizeof(*arena);
#endif
    free(arena);
#ifdef CLYTH_ARENA_PROBE
    reclaimed++;
#endif
}

#ifdef CLYTH_POSITION_AUDIT
void positionBlockAcquired(size_t payload, size_t bytes);
#endif

static uint8_t *reserve_storage(Arena *arena, int32_t count, int32_t alignment, int32_t minimum, int32_t *offset) {
    if (!arena || count <= 0 || count > INT32_MAX-arena->end) return NULL;
    Block *block = arena->last;
    int32_t padding = block ? (alignment-block->used % alignment) % alignment : 0;
    if (!block || padding > block->capacity-block->used ||
        count > block->capacity-block->used-padding || padding > INT32_MAX-arena->end-count) {
        int32_t capacity = count < minimum ? minimum : count;
        if ((size_t)capacity > SIZE_MAX-sizeof(*block)) return NULL;
        block = malloc(sizeof(*block)+(size_t)capacity);
        if (!block) return NULL;
        *block = (Block){arena->last, arena->end, 0, capacity};
        arena->last = block;
#ifdef CLYTH_STORE_AUDIT
        account(sizeof(*block)+(size_t)capacity);
#endif
#ifdef CLYTH_POSITION_AUDIT
        positionBlockAcquired((size_t)capacity, sizeof(*block) + (size_t)capacity);
#endif
        padding = 0;
#ifdef CLYTH_ARENA_PROBE
        blocks++;
#endif
    }
    if (padding) memset(block->bytes+block->used, 0, (size_t)padding);
    uint8_t *address = block->bytes+block->used+padding;
    if (offset) *offset = arena->end+padding;
    block->used += padding+count;
    arena->end += padding+count;
#ifdef CLYTH_ARENA_PROBE
    reservations++;
#endif
    return address;
}

#ifdef CLYTH_SCOPED_STORE
void *clyth_arch_store_reserve(Arena *arena, uint64_t bytes, uint64_t alignment, int32_t cleanup) {
    const size_t prefix = cleanup ? sizeof(StoreDrop) : 0;
    if (!bytes || bytes > INT32_MAX-prefix || !alignment ||
        _Alignof(void *) % alignment || prefix % alignment) return NULL;
#ifdef CLYTH_STORE_AUDIT
    const char *fail = getenv("CLYTH_STORE_REFUSE");
    if (++attempted && fail && strtoul(fail,NULL,10) == attempted) {
        canceled++;
        return NULL;
    }
#endif
    uint8_t *raw = reserve_storage(arena, (int32_t)(bytes+prefix),
        cleanup ? (int32_t)_Alignof(StoreDrop) : (int32_t)alignment, 256, NULL);
    if (!raw) return NULL;
#ifdef CLYTH_STORE_AUDIT
    payload += bytes;
    if ((uintptr_t)(raw+prefix) % alignment) abort();
#endif
    return raw + prefix;
}

void clyth_arch_store_commit(Arena *arena, void *object, void (*destroy)(void *)) {
    StoreDrop *entry = (StoreDrop *)((uint8_t *)object - sizeof(StoreDrop));
    *entry = (StoreDrop){arena->drops, destroy};
    arena->drops = entry;
#ifdef CLYTH_STORE_AUDIT
    committed++;
#endif
}
#endif

int32_t clyth_arch_arena_reserve(Arena *arena, int32_t count, int32_t first) {
    if (first < 0 || first > UINT8_MAX) return -1;
    int32_t start;
    uint8_t *address = reserve_storage(arena, count, 1, 16, &start);
    if (!address) return -1;
    memset(address, 0, (size_t)count);
    address[0] = (uint8_t)first;
    return start;
}

typedef struct { int32_t x, y; } ArenaPosition;
_Static_assert(sizeof(ArenaPosition) == 2 * sizeof(int32_t), "Position ABI");
_Static_assert(offsetof(ArenaPosition, y) == sizeof(int32_t), "Position y offset");
_Static_assert(_Alignof(ArenaPosition) == _Alignof(int32_t), "Position alignment");

ArenaPosition *clyth_arch_arena_position(Arena *arena, int32_t x, int32_t y) {
    uint8_t *address = reserve_storage(arena, sizeof(ArenaPosition), _Alignof(ArenaPosition), 16, NULL);
    if (!address) return NULL;
    ArenaPosition initialized = {x, y};
    memcpy(address, &initialized, sizeof(initialized));
#ifdef CLYTH_ARENA_PROBE
    if ((uintptr_t)address % _Alignof(ArenaPosition)) abort();
#endif
    return (ArenaPosition *)address;
}

int32_t clyth_arch_arena_read(const Arena *arena, int32_t start, int32_t extent, int32_t offset) {
    if (start < 0 || extent <= 0 || (uint32_t)offset >= (uint32_t)extent ||
        offset > INT32_MAX-start) return -1;
    int32_t index = start + offset;
    if (!arena || index >= arena->end) return -2;
    const Block *block = arena->last;
    while (block->start > index) block = block->previous;
    return block->bytes[index-block->start];
}

// Each supported Path field is an independently allocated owned descriptor.
void *clyth_arch_arena_path(Arena *arena, int32_t fields) {
    if (fields < 1 || fields > 3) return NULL;
    int32_t minimum = fields == 3 ? 128 : 16;
    return reserve_storage(arena, (int32_t)sizeof(void *) * fields, _Alignof(void *), minimum, NULL);
}

#ifdef CLYTH_ARENA_PROBE
static int path_buffer_dropped;

// Only the test build redirects the final directory-buffer free here.
void clyth_arch_path_buffer_free(void *buffer) {
    if (!buffer || path_buffer_dropped || reclaimed) abort();
    path_buffer_dropped = 1;
    free(buffer);
    fputs("path vector buffer freed\n", stderr);
}
#endif

#ifdef CLYTH_POSITION_BATCH
// The focused batch harness holds this owner outside generated code. The
// Position pointers in the directory never leave one generated invocation.
#ifdef CLYTH_POSITION_AUDIT
void positionArenaObjectPlaced(size_t bytes);
#endif

int32_t *positionArenaPrepare(int32_t estimate) {
    if (estimate < 0 || estimate > INT32_MAX / (int32_t)sizeof(ArenaPosition)) return NULL;
    int32_t *owner = acquireDMARegion();
    if (!owner || !estimate) return owner;
    Arena *arena = (Arena *)owner;
    int32_t bytes = estimate * (int32_t)sizeof(ArenaPosition);
    if (!reserve_storage(arena, bytes, _Alignof(ArenaPosition), 16, NULL)) {
        releaseDMARegion(owner);
        return NULL;
    }
    arena->last->used = 0;
    arena->end = 0;
    return owner;
}

void *positionArenaPlace(Arena *arena) {
    void *object = reserve_storage(arena, sizeof(ArenaPosition), _Alignof(ArenaPosition), 16, NULL);
#ifdef CLYTH_POSITION_AUDIT
    if (object) positionArenaObjectPlaced(sizeof(ArenaPosition));
#endif
    return object;
}

// Retain one fitted block. The caller invokes this only after the generated
// function has returned and destroyed the directory that held the pointers.
void positionArenaReset(int32_t *owner) {
    Arena *arena = (Arena *)owner;
    if (!arena || !arena->last || arena->last->previous) abort();
    arena->last->used = 0;
    arena->last->start = 0;
    arena->end = 0;
}

size_t positionArenaHeaderBytes(void) { return sizeof(Arena); }
#endif

typedef struct {
    int32_t capacity, used;
    ArenaPosition items[];
} PositionReservations;
_Static_assert(offsetof(PositionReservations, items) % _Alignof(ArenaPosition) == 0,
               "Position reservation alignment");

// A per-object run claims one cell at a time inside its own fitted range.
// The bulk run reserves the entire typed range and needs no cursor in it.
int64_t clyth_arch_position_slice_reserve(Arena *arena, int32_t count, bool separate) {
#ifdef CLYTH_ARENA_PROBE
    if (getenv("CLYTH_POSITION_FAIL_RESERVE")) return 0;
#endif
    size_t prefix = separate ? offsetof(PositionReservations, items) : 0;
    if (count <= 0 || (size_t)count > ((size_t)INT32_MAX - prefix) / sizeof(ArenaPosition)) return 0;
    int32_t bytes = (int32_t)(prefix + (size_t)count * sizeof(ArenaPosition));
    void *storage = reserve_storage(arena, bytes, _Alignof(ArenaPosition), 16, NULL);
    if (!storage) return 0;
#ifdef CLYTH_ARENA_PROBE
    if ((uintptr_t)storage % _Alignof(ArenaPosition)) abort();
#endif
    if (!separate) return (int64_t)(uintptr_t)storage;
    PositionReservations *run = storage;
    run->capacity = count;
    run->used = 0;
    return (int64_t)(uintptr_t)run->items;
}

bool clyth_arch_position_slice_next(int64_t address, int32_t index) {
    if (!address || index < 0) return false;
    PositionReservations *run = (PositionReservations *)((uint8_t *)(uintptr_t)address -
                                    offsetof(PositionReservations, items));
    if (index != run->used || index >= run->capacity) return false;
    run->used++;
#ifdef CLYTH_ARENA_PROBE
    position_cells++;
#endif
    return true;
}

void clyth_arch_arena_reset(Arena *arena) {
    finish_store(arena);
    Block *block = arena->last;
    while (block) {
        Block *previous = block->previous;
#ifdef CLYTH_STORE_AUDIT
        live_bytes -= sizeof(*block)+(size_t)block->capacity;
#endif
        free(block);
#ifdef CLYTH_ARENA_PROBE
        freed++;
#endif
        block = previous;
    }
    *arena = (Arena){0};
}

int32_t clyth_arch_position_batch_input(int32_t field) {
    const char *input = getenv(field ? "CLYTH_BULK_ROUNDS" : "CLYTH_BULK_COUNT");
    if (!input) return 0;
    char *end;
    long value = strtol(input, &end, 10);
    if (!*input || *end || value < 0 || value > 1000000) return -1;
    return (int32_t)value;
}

#ifdef CLYTH_ARENA_PROBE
// Only the separate contiguous-owner audit redirects these two calls.
void *clyth_arch_owned_positions_audit_malloc(size_t size) {
    void *payload = malloc(size);
    if (payload) fprintf(stderr, "owned positions allocated=%zu\n", size);
    return payload;
}

void clyth_arch_owned_positions_audit_free(void *payload) {
    if (payload) fputs("owned positions freed\n", stderr);
    free(payload);
}
#endif

#ifdef CLYTH_ARENA_PROBE
static void *grouped_positions;
static unsigned grouped_allocations, grouped_releases, separate_allocations, separate_releases, group_pushes;

static void report_grouped_positions(void) {
    fprintf(stderr, "grouped positions=%u/%u separate=%u/%u\n",
            grouped_allocations, grouped_releases, separate_allocations, separate_releases);
    fprintf(stderr, "directory growth calls=%u\n", group_pushes);
}

void *clyth_arch_grouped_positions_malloc(size_t size) {
    static bool registered;
    if (!registered) {
        if (atexit(report_grouped_positions)) abort();
        registered = true;
    }
    if (size>8 && getenv("CLYTH_GROUP_FAIL_RESERVE")) return NULL;
    void *payload = malloc(size);
    if (payload && size>8) {
        if (grouped_positions) abort();
        grouped_positions = payload;
        grouped_allocations++;
    } else if (payload) {
        separate_allocations++;
    }
    return payload;
}

void clyth_arch_grouped_positions_free(void *payload) {
    if (payload && payload==grouped_positions) {
        grouped_positions = NULL;
        grouped_releases++;
    } else if (payload) {
        separate_releases++;
    }
    free(payload);
}

extern void d_push(void *directory, void *item);
extern void clyth_acquire_failed(void);
void clyth_arch_grouped_positions_push(void *directory, void *item) {
    if (++group_pushes==2 && getenv("CLYTH_GROUP_FAIL_APPEND")) {
        clyth_acquire_failed();
        return;
    }
    d_push(directory,item);
}
#endif
