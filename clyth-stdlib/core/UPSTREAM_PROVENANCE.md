# Implementation provenance

The target library consists of native Clyth source modules. The compiler supplies the primitive operations used by those modules. See the README for the runtime link boundary.

## clyth-stdlib@1.1.0

Project https://github.com/mali5820k/Cobralyth/tree/main/clyth-stdlib/core

Revision `1.1.0`. License `MIT`.

Copyright (c) 2022 Muhammad H. Ali (mali5820k)

Original native Clyth modules, checked ABI adapters, target packaging and tests.

## cc

Project https://github.com/JacksonAllan/CC

Revision `2d62942eb2369b5387e0c4f2aa06f052004d16e0`. License `MIT`.

https://github.com/JacksonAllan/CC/tree/2d62942eb2369b5387e0c4f2aa06f052004d16e0

Jackson L. Allan, copyright (c) 2022–2025 (LICENSE); 2022–2024 (cc.h)

- [src/collections/index.clyth](src/collections/index.clyth) — Verstable index operations
- [src/collections/buckets.clyth](src/collections/buckets.clyth) — CC-derived row storage, independent element copying and payload publication. Clyth owns transaction ordering and deterministic rollback.
- [src/collections/list.clyth](src/collections/list.clyth) — Doubly linked list
- [src/collections/vector.clyth](src/collections/vector.clyth) — Growable array operations
- `keyWidth`, `valueWidth`, `keyOffset`, `width`, `dropRow` — Key/value bucket layout and row operations, including the zero-width mapped component of Set. The production probe policy derives from Boost.Unordered. [Pinned source](https://github.com/JacksonAllan/CC/blob/2d62942eb2369b5387e0c4f2aa06f052004d16e0/cc.h)

## rapidhash

Project https://github.com/Nicoshev/rapidhash

Revision `516ba6f041dd6cde632f163988b5938f6f8dc2f9`. License `MIT`.

https://github.com/Nicoshev/rapidhash/tree/516ba6f041dd6cde632f163988b5938f6f8dc2f9

Nicolas De Carli, copyright 2025 (LICENSE) and 2026 (header)

Wang Yi, wyhash predecessor credited in the header

- [src/hashing.clyth](src/hashing.clyth) — RapidHash v4 counted-byte and serialized-word hashing

## tables-unordered-dense

Project https://github.com/martinus/unordered_dense

Revision `v4.8.1 3234af2c03549bc85656bfd3a86993bf1cd8aef1`. License `MIT`.

https://github.com/martinus/unordered_dense/tree/3234af2c03549bc85656bfd3a86993bf1cd8aef1

Copyright (c) 2022 Martin Leitner-Ankerl <martin.ankerl@gmail.com>

- [src/collections/buckets.clyth](src/collections/buckets.clyth) — Private scalarHash for integer key insert, rehash and query. Ordinary hash_value, record hashing and public byte hashing keep their previous definitions.

## tables-wyhash-lineage

Project https://github.com/wangyi-fudan/wyhash

Revision `Indirect through unordered_dense 3234af2c03549bc85656bfd3a86993bf1cd8aef1; upstream did not specify its original wyhash commit. Unlicense text verified at e4764a0b637d34d3421a7760affada9288b625a8.`. License `Unlicense`.

https://github.com/martinus/unordered_dense/blob/3234af2c03549bc85656bfd3a86993bf1cd8aef1/include/ankerl/unordered_dense.h

Wang Yi and wyhash contributors

- [src/collections/buckets.clyth](src/collections/buckets.clyth) — Origin of multiply-and-fold named by the upstream unordered_dense header.

## tables-boost-unordered

Project https://github.com/boostorg/unordered

Revision `boost-1.90.0 11e05a3c4c449a46819f0030e7d105fbc154d476`. License `BSL-1.0`.

https://github.com/boostorg/unordered/tree/11e05a3c4c449a46819f0030e7d105fbc154d476

Copyright 2022-2025 Joaquin M Lopez Munoz.

Copyright 2023 Christian Mazakas.

Copyright 2024 Braden Ganetsky.

- [src/collections/buckets.clyth](src/collections/buckets.clyth) — Boost.Unordered FOA grouped storage and mask probing, cached shift, prefetch, validated group/lane/payload lookup and update, available-lane insertion, anti-drift erase, and same-layout fast copy. Clyth supplies typed ownership and rollback.
- `fingerprint`, `matchWord`, `overflowMask`, `cacheGroupPosition`, `groupStart` — 15 occupied lanes, overflow classes, replicated fingerprints, mask and cached group shift [Pinned source](https://github.com/boostorg/unordered/blob/11e05a3c4c449a46819f0030e7d105fbc154d476/include/boost/unordered/detail/foa/core.hpp)
- `controls`, `payloadGroup`, `payloadBytes`, `allocateBlocks` — group-indexed 15-row payload and aligned control region; scalar coallocation follows Boost layout. Clyth separately allocates managed rows and chooses concrete widths. [Pinned source](https://github.com/boostorg/unordered/blob/11e05a3c4c449a46819f0030e7d105fbc154d476/include/boost/unordered/detail/foa/core.hpp)
- `firstCandidate`, `furtherRows`, `find`, `matches`, `applyHit` — conditional payload prefetch, low-lane selection, retrying the mask, key check, overflow exit and quadratic continuation. The located group, lane and row feed successful lookup and replacement. [Pinned source](https://github.com/boostorg/unordered/blob/11e05a3c4c449a46819f0030e7d105fbc154d476/include/boost/unordered/detail/foa/core.hpp)
- `claim`, `insertMissing`, `rehashTracked` — available-lane selection, group overflow marking and placement on growth. Clyth stages copying and reserves room before committing ownership. [Pinned source](https://github.com/boostorg/unordered/blob/11e05a3c4c449a46819f0030e7d105fbc154d476/include/boost/unordered/detail/foa/core.hpp)
- `eraseDirect`, `eraseAt`, `eraseMatched` — reuse of located row and control byte, clearing occupancy and reducing the growth limit on possible overflow. Clyth validates cleanup hooks and drops exactly one owner. [Pinned source](https://github.com/boostorg/unordered/blob/11e05a3c4c449a46819f0030e7d105fbc154d476/include/boost/unordered/detail/foa/core.hpp)
- `stageLayout`, `cloneIntoEmpty`, `acquireChildOwners` — preserve placement and metadata on eligible independent copies. Clyth acquires independent children and rolls back partially initialized rows. [Pinned source](https://github.com/boostorg/unordered/blob/11e05a3c4c449a46819f0030e7d105fbc154d476/include/boost/unordered/detail/foa/core.hpp)
