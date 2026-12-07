# MECC OG solver checks

`main.clyth` returns `og_ownership_self_test()` (zero on success). The solver is
compiler data only. It does not invoke MECC 1.x or emit runtime ownership tables.

Input APIs collect the complete ownership/lifetime graph before `og_solve`.
An Entity starts with incomplete lifetime, cleanup, and backing evidence. Only
`og_close_entity` certifies those independent facts. Unknown borrow endpoints or
an explicit guard requirement retain a single selected owner and choose the OG
dynamic EC guard. A definite invalid move/graph produces `Invalid`, not fallback.

All candidate owner sockets are lifetime constraints: non-selected references
become borrows. Selection chooses the shortest sufficient lifetime, prioritizes
containers/Estates over scalars at equal lifetime, preserves an otherwise equal
existing owner, then uses stable semantic identity. Assignment/insertion order
is not an ownership instruction. Explicit moves and independent copies are
represented separately. This prototype rejects conflicting moves without a
source-certified temporal ordering; it does not guess an ordering.

A promotion is Entity-local. Split records mean unrelated Entities retain their
shorter original cleanup domain. Ownership cycles are broken by one stable
Entity moving to an independent sufficient Estate. Borrow cycles do not own.
Cross-thread borrows preserve one owner and carry a synchronization obligation.
The lowerer must discharge that obligation or reject the unsupported input.

Mutation invalidates all solutions by revision. Re-solving removes derived
operations from the next input and resets socket-erasure diagnostics. The graph
uses per-Entity linked socket indexes, allocation-free tree dominance/LCA, and a
revision-keyed dominance cache only for explicit non-tree lifetime constraints.
The cache is compiler analysis storage, never target runtime ownership metadata.

Tests cover equal lifetime container priority, both candidate permutations,
preservation of equivalent existing ownership, shortest lifetime, Entity-minimal
promotion/split, sibling-thread lifetime, unknown dynamic guard, incomplete
cleanup/backing, independent copy, generation identity, explicit safe/unsafe
moves, containment-cycle separation, deterministic re-solving, mutation and
cache invalidation, stale erasure, and malformed graph rejection.
