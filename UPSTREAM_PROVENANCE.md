# Implementation provenance

Clyth V1.0.0, release packaging revision 6.

The Go seed, Clyth self-hosted frontend, Kite, LAEC-OG, Core IR and drivers are original Clyth work except for the sections specifically identified in the unchanged frozen registry. Original project contributions retain the historic project MIT notice.

## cc

production adaptation and research.

License `MIT`. Jackson L. Allan, copyright (c) 2022–2025 (LICENSE); 2022–2024 (cc.h)

Upstream revision: `2d62942eb2369b5387e0c4f2aa06f052004d16e0`.

Git commit `2d62942eb2369b5387e0c4f2aa06f052004d16e0`.

Pinned upstream source revision from the qualified component registry.

- `third-party/cc/cc.h` — SHA-256 `1d0c52723e4be80c1e0a53cb531ade2d6a8fa06d1549b4b3ccd52dda89059e49`.

[Revision or distribution evidence](https://github.com/JacksonAllan/CC/tree/2d62942eb2369b5387e0c4f2aa06f052004d16e0)

- Verstable index operations.
- CC-derived row storage, independent element copying and payload publication. Clyth owns transaction ordering and deterministic rollback.
- Doubly linked list.
- Growable array operations.
- Shared payload layout, independent key/value copying, row publication and destruction. Probe policies have separate provider entries.
- CC contiguous-vector range insertion and removal in the existing emitted dense splice operations. Alias preparation, fallible copy transactions, Clyth cleanup and LLVM emission are Clyth-specific. This predates the STC/M*LIB experiment.
- The existing CC-derived key/value row layout and independent payload acquisition are the starting point for the copy candidates. The slot journal, packed-row directory and rollback cursor are original Clyth implementations.
- Operates on the CC-derived key/value row layout and independently reacquires child owners.
- Uses the CC-derived key/value row and independent publication layout. Clone ordering, domain certification and construction are original Clyth work.
- Uses the CC-derived key/value row and independent publication layout. Clone ordering, domain certification and construction are original Clyth work.
- Uses the CC-derived key/value row and independent publication layout. Clone ordering, domain certification and construction are original Clyth work.
- Uses the CC-derived key/value row and independent publication layout. Clone ordering, domain certification and construction are original Clyth work.
- Uses the CC-derived key/value row and independent publication layout. Clone ordering, domain certification and construction are original Clyth work.
- Uses the CC-derived key/value row and independent publication layout. Clone ordering, domain certification and construction are original Clyth work.
- Uses the CC-derived key/value row and independent publication layout. Clone ordering, domain certification and construction are original Clyth work.
- Uses the CC-derived key/value row and independent publication layout. Clone ordering, domain certification and construction are original Clyth work.
- Uses the CC-derived key/value row and independent publication layout. Clone ordering, domain certification and construction are original Clyth work.

Files include `compiler/selfhost/packed_splice.clyth`, `experimental/clone-locality/affine.in`, `experimental/clone-locality/batch.in`, `experimental/clone-locality/candidates.py`, `experimental/clone-locality/packed.in`, `experimental/clone-locality/split.py`, `experimental/containers/providers/buckets.clyth`, `experimental/ordered-clone/candidate.py`, `experimental/ordered-clone/columns.py`, `experimental/ordered-clone/scoped.py`, `experimental/ordered-clone/storage.in`, `experimental/probe-reuse/layouts.py`, `experimental/probe-reuse/local-copy.in`, `stdlib/collections/buckets.clyth`, `stdlib/collections/index.clyth`, `stdlib/collections/list.clyth`, `stdlib/collections/vector.clyth`.

[Upstream source](https://github.com/JacksonAllan/CC/tree/2d62942eb2369b5387e0c4f2aa06f052004d16e0)

## rapidhash

production adaptation and research.

License `MIT`. Nicolas De Carli, copyright 2025 (LICENSE) and 2026 (header) Wang Yi, wyhash predecessor credited in the header

Upstream revision: `516ba6f041dd6cde632f163988b5938f6f8dc2f9`.

Git commit `516ba6f041dd6cde632f163988b5938f6f8dc2f9`.

Pinned upstream source revision from the qualified component registry.

- `third-party/rapidhash/rapidhash.h` — SHA-256 `67e497d9ef2aa784d3df22f70e63d7c3a45868d7e1914fc6fe95d84cb3255b0c`.

[Revision or distribution evidence](https://github.com/Nicoshev/rapidhash/tree/516ba6f041dd6cde632f163988b5938f6f8dc2f9)

- RapidHash v4 counted-byte and serialized-word hashing.
- RapidHash C byte-buffer entry.

Files include `runtime/platform.c`, `stdlib/hashing.clyth`.

[Upstream source](https://github.com/Nicoshev/rapidhash/tree/516ba6f041dd6cde632f163988b5938f6f8dc2f9)

## stc

production adaptation and research.

License `MIT`. Tyge Løvset, copyright (c) 2026

Upstream revision: `7928d53440aa2df51d434d5fed8d314df1fb371f`.

Git commit `7928d53440aa2df51d434d5fed8d314df1fb371f`.

Pinned upstream source revision from the qualified component registry.

- `third-party/experimental/stc/include/stc/common.h` — SHA-256 `90bad85594b0f0e2d484fce866a7b8441c23191f52ff9b53c4cb74d4f9a5d5fb`.
- `third-party/experimental/stc/include/stc/cstr.h` — SHA-256 `39c889ee4cbd6fa4da14464f7b93d1be288ebbb07d6eed3c4ddd6348df8c0a6a`.

[Revision or distribution evidence](https://github.com/stclib/STC/tree/7928d53440aa2df51d434d5fed8d314df1fb371f)

- hashmap.h and hashset.h. Robin Hood probing, packed fragments and distances, backward-shift erase and growth. Saturated distance recovery and preallocated scratch storage are Clyth adaptations.
- types.h, priv/cstr_prv.h, priv/cstr_prv.c and common.h. Three-word cstr layout, 22-byte inline threshold, complemented capacity, append growth, counted search and nonoverlapping replacement. csview and csviewz supply the counted range and terminated suffix concepts. Owner-and-offset transport, checked termination after mutation, transactional allocation and strict counted UTF-8 validation are Clyth implementations.
- The upstream contiguous-array append growth policy, with checked Clyth element-count limits. Other array operations use existing Clyth lowering.
- The 22-byte threshold is drawn from STC cstr on LP64. The four-byte counted ABI header, lexical buffer, heap authority check and LLVM control flow were designed for Clyth. No upstream implementation text was translated into this LLVM helper.
- 22-byte short-copy cutoff follows LP64 cstr. Native lexical placement, direct range construction and cleanup are independent Kite work.
- 22-byte cutoff follows LP64 cstr; independent Kite placement.

Files include `compiler/selfhost/lexical_text.clyth`, `experimental/containers/compiler/local_text.clyth`, `experimental/containers/compiler/local_text.ll`, `experimental/containers/providers/cstr.clyth`, `experimental/containers/providers/stc-vector.clyth`, `experimental/containers/providers/stc.clyth`.

[Upstream source](https://github.com/stclib/STC/tree/7928d53440aa2df51d434d5fed8d314df1fb371f)

## mlib

research or external control only.

License `BSD-2-Clause`. Patrick Pelissier, copyright (c) 2017–2026; see each header for original years

Upstream revision: `93cddfb56c32976d8aeefd45ef9094167f64b285`.

Git commit `93cddfb56c32976d8aeefd45ef9094167f64b285`.

Pinned upstream source revision from the qualified component registry.

- `third-party/experimental/mlib/m-array.h` — SHA-256 `46e93d162347c64e79fee20d28ed3b4dda1f71afb373d35129442bb306e02e05`.
- `third-party/experimental/mlib/m-core.h` — SHA-256 `ef4f3a85a7ee79eea8ac376bce7a61c68ca03de8daedba8392ddbecc39164c36`.

[Revision or distribution evidence](https://github.com/P-p-H-d/mlib/tree/93cddfb56c32976d8aeefd45ef9094167f64b285)

- m-dict.h indexed row pool, cached hash and intrusive free row reuse.
- m-dict.h DICT_OA inline storage. Clyth substitutes a byte sidecar for reserved key values.
- Shared triangular probing, tombstones and load thresholds. Pre-commit growing and shrinking preserve Clyth allocation-failure semantics.
- The upstream contiguous-array append growth policy, with checked Clyth element-count limits. Other array operations use existing Clyth lowering.

Files include `experimental/containers/providers/mlib-dict.clyth`, `experimental/containers/providers/mlib-oa.clyth`, `experimental/containers/providers/mlib-probe.clyth`, `experimental/containers/providers/mlib-vector.clyth`.

[Upstream source](https://github.com/P-p-H-d/mlib/tree/93cddfb56c32976d8aeefd45ef9094167f64b285)

## unicode-ucd

research or external control only.

License `Unicode-DFS-2016`. Unicode, Inc.

Upstream revision: `Unicode 15.0.0`.

Versioned Unicode data release and derived STC source file. Independent Unicode Git commit unspecified.

- `Unicode 15.0.0 official UCD.zip` — SHA-256 `5fbde400f3e687d25cc9b0a8d30d7619e76cb2f4c3e85ba9df8ec1312cb6718c`.
- `third-party/experimental/stc/include/stc/priv/utf8_tab.c` — SHA-256 `33f7280f52923a949701946e82f775b272af33b29dfe8b6e91a9183ae68e444f`.

[Revision or distribution evidence](https://www.unicode.org/Public/zipped/15.0.0/UCD.zip)

- STC src/utf8_tab.py reads UnicodeData.txt. Source-only or native control scope; the Clyth scalar validator uses no case tables.

Files include `third-party/experimental/stc/include/stc/priv/utf8_tab.c`.

[Upstream source](https://www.unicode.org/Public/15.0.0/ucd/)

## utf8-dfa

research or external control only.

License `MIT`. Bjoern Hoehrmann

Upstream revision: `2008–2010 decoder as cited in pinned STC`.

Git commit `7928d53440aa2df51d434d5fed8d314df1fb371f`.

The commit is the STC containing revision. Its decoder credits Björn Höhrmann; a separate original decoder Git revision is unspecified.

- `third-party/experimental/stc/include/stc/priv/utf8_decode.h` — SHA-256 `bf4902df54e10d8a260847ba547a1343014d754b54dfaceaf5b8de5a18908c1a`.

[Revision or distribution evidence](https://github.com/stclib/STC/tree/7928d53440aa2df51d434d5fed8d314df1fb371f)

- The STC native header cites this decoder. The experimental Clyth UTF-8 validator is independently implemented.

Files include `third-party/experimental/stc/include/stc/priv/utf8_decode.h`.

[Upstream source](https://bjoern.hoehrmann.de/utf-8/decoder/dfa/)

## mimalloc

statically linked runtime.

License `MIT`. Microsoft Corporation, Microsoft Research and Daan Leijen. Original per-file notices retained.

Upstream revision: `v3.7.1 (1c842769cd1ef35f044f659804806505b58f0b48)`.

Git commit `1c842769cd1ef35f044f659804806505b58f0b48`.

Pinned upstream source revision from the qualified component registry.

- `third-party/mimalloc/include/mimalloc/alloc/alloc.h` — SHA-256 `d8b79f1a609190b2a4725d005099e097a7b2943084c21005161fe25b1eb17635`.
- `third-party/mimalloc/include/mimalloc/alloc/free.h` — SHA-256 `702b4f12ecd54c52d7213ee42df83fe0baab3549b4fefa704e5f37b3a636e0e2`.

[Revision or distribution evidence](https://github.com/microsoft/mimalloc/tree/1c842769cd1ef35f044f659804806505b58f0b48)

- Production Linux musl malloc family and cross-thread deallocation.

Files include `runtime/allocator.c`.

[Upstream source](https://github.com/microsoft/mimalloc/tree/1c842769cd1ef35f044f659804806505b58f0b48)

## sort-glidesort

research or external control only.

License `MIT OR Apache-2.0`. Orson Peters, author of Glidesort 0.1.2; Apache-2.0 chosen for the experimental adaptation.

Upstream revision: `a9bac7f27179d7d2d97ab6fdebbd42dd6477de3d`.

Git commit `a9bac7f27179d7d2d97ab6fdebbd42dd6477de3d`.

Pinned upstream source revision from the qualified component registry.

- `src/lib.rs` — SHA-256 `7d5c1dc5f832c0aebdfd96f1301fdad50b4992dd9529d46b23841d95fe577ed8`.

[Revision or distribution evidence](https://github.com/orlp/glidesort/tree/a9bac7f27179d7d2d97ab6fdebbd42dd6477de3d)

- LogicalRun creation and merge states, bidirectional stable partition and buffered triple/quad merging.
- shared/pivot.rs credits Glidesort for recursive median sampling; merge-tree scaling and depth also have Glidesort lineage.
- Unmodified upstream Rust crate as a stable control.

Files include `experimental/sorting/glide.clyth`, `experimental/sorting/rust-sort.clyth`, `experimental/sorting/rust.rs`.

[Upstream source](https://github.com/orlp/glidesort/tree/a9bac7f27179d7d2d97ab6fdebbd42dd6477de3d)

## sort-rust-core

research or external control only.

License `MIT OR Apache-2.0`. Copyright (c) The Rust Project Contributors Driftsort: Orson Peters and Lukas Bergdoll; ipnsort: Lukas Bergdoll and Orson Peters.

Upstream revision: `58cf8f9c35b355199727627d07ae34a4e2846d67`.

Git commit `58cf8f9c35b355199727627d07ae34a4e2846d67`.

Pinned upstream source revision from the qualified component registry.

- `library/core/src/slice/sort/stable/mod.rs` — SHA-256 `3f2b2d8543a1cb91c9352e041bed49949a31cbd4b1030ec1a82cca1304cb22d3`.

[Revision or distribution evidence](https://github.com/rust-lang/rust/tree/58cf8f9c35b355199727627d07ae34a4e2846d67)

- core slice/sort stable/drift, stable/quicksort, stable/merge, unstable/quicksort, unstable/heapsort and shared/pivot; checked scalar/index implementation.
- Installed slice sort_by and sort_unstable_by controls, default build.

Files include `experimental/sorting/rust-sort.clyth`, `experimental/sorting/rust.rs`.

[Upstream source](https://github.com/rust-lang/rust/tree/58cf8f9c35b355199727627d07ae34a4e2846d67)

## sort-quadsort

research or external control only.

License `Unlicense`. Igor van den Hoven (scandum), quadsort 1.2.1.3

Upstream revision: `4c357224cd9b53382248affc64e295726697bd35`.

Git commit `4c357224cd9b53382248affc64e295726697bd35`.

Pinned upstream source revision from the qualified component registry.

- `src/quadsort.h` — SHA-256 `cbf5c7a81b8b72a9029887a4f6a9c7d2de72c1b0da0c9dc2b51f216957fcd933`.

[Revision or distribution evidence](https://github.com/scandum/quadsort/tree/4c357224cd9b53382248affc64e295726697bd35)

- Unmodified header and included quadsort.c supply quadsort_prim and quadsort_size; no Clyth translation.

Files include `experimental/sorting/quad.c`.

[Upstream source](https://github.com/scandum/quadsort/tree/4c357224cd9b53382248affc64e295726697bd35)

## sort-libstdcxx

research or external control only.

License `GPL-3.0-or-later WITH GCC-exception-3.1`. Free Software Foundation, Inc. Hewlett-Packard Company (1994) and Silicon Graphics Computer Systems, Inc. (1996), permissions in the original header.

Upstream revision: `Installed GCC 16.2.1 20260819 (Red Hat 16.2.1-2); bits/stl_algo.h sha256 b1b7526cce2cbc6e734eaec98efbe30daaa8029f489bffbd9f0b5adb266b2241`.

Distribution-packaged GCC control. The package version and the exact installed header bytes are the recorded source identity.

- `Installed bits/stl_algo.h` — SHA-256 `b1b7526cce2cbc6e734eaec98efbe30daaa8029f489bffbd9f0b5adb266b2241`.

- Installed libstdc++ std::sort templates; no Clyth translation.

Files include `experimental/sorting/native.cpp`.

[Upstream source](https://gcc.gnu.org/git/?p=gcc.git)

## tables-unordered-dense

production adaptation and research.

License `MIT`. Copyright (c) 2022 Martin Leitner-Ankerl <martin.ankerl@gmail.com>

Upstream revision: `v4.8.1 3234af2c03549bc85656bfd3a86993bf1cd8aef1`.

Git commit `3234af2c03549bc85656bfd3a86993bf1cd8aef1`.

Pinned upstream source revision from the qualified component registry.

- `include/ankerl/unordered_dense.h` — SHA-256 `bc1174255ec5052ec6b82d69fb8e58b4d29615306996241df33f2c4cc47465a1`.

[Revision or distribution evidence](https://github.com/martinus/unordered_dense/tree/3234af2c03549bc85656bfd3a86993bf1cd8aef1)

- detail::wyhash::hash(uint64_t), multiply with golden-ratio constant then xor the high and low product halves; existing native Clyth RapidHash supplies the fold.
- Private scalarHash for integer key insert, rehash and query. Ordinary hash_value, record hashing and public byte hashing keep their previous definitions.
- same integer hash as scalar.clyth for hashbrown matched control.
- v4.8.1 map/set unchanged; build-only dependency.
- Native dense and segmented Map/Set controls and the public integer hash functor in separately labeled emhash-family controls.

Files include `experimental/clone-locality/providers.hpp`, `experimental/table-study/native.cpp`, `experimental/table-study/native.rs`, `experimental/table-study/scalar.clyth`, `stdlib/collections/buckets.clyth`.

[Upstream source](https://github.com/martinus/unordered_dense/tree/3234af2c03549bc85656bfd3a86993bf1cd8aef1)

## tables-wyhash-lineage

production adaptation and research.

License `Unlicense`. Wang Yi and wyhash contributors

Upstream revision: `Indirect through unordered_dense 3234af2c03549bc85656bfd3a86993bf1cd8aef1; upstream did not specify its original wyhash commit. Unlicense text verified at e4764a0b637d34d3421a7760affada9288b625a8.`.

Git commit `3234af2c03549bc85656bfd3a86993bf1cd8aef1`.

Commit identifies the containing unordered_dense header. Its original wyhash implementation revision was not recorded; the separately recorded Unlicense reference establishes the license text only.

- `include/ankerl/unordered_dense.h` — SHA-256 `bc1174255ec5052ec6b82d69fb8e58b4d29615306996241df33f2c4cc47465a1`.

[Revision or distribution evidence](https://github.com/martinus/unordered_dense/blob/3234af2c03549bc85656bfd3a86993bf1cd8aef1/include/ankerl/unordered_dense.h)

- Multiply-and-fold intellectual lineage credited by unordered_dense; no additional wyhash source file integrated.
- Origin of multiply-and-fold named by the upstream unordered_dense header.
- same scalar mixer for the matched SwissTable control.

Files include `experimental/table-study/native.rs`, `experimental/table-study/scalar.clyth`, `stdlib/collections/buckets.clyth`.

[Upstream source](https://github.com/martinus/unordered_dense/blob/3234af2c03549bc85656bfd3a86993bf1cd8aef1/include/ankerl/unordered_dense.h)

## tables-boost-unordered

production native Clyth adaptation, experimental adaptations, and native benchmark control.

License `BSL-1.0`. Copyright 2022-2025 Joaquin M Lopez Munoz. Copyright 2023 Christian Mazakas. Copyright 2024 Braden Ganetsky.

Upstream revision: `boost-1.90.0 11e05a3c4c449a46819f0030e7d105fbc154d476`.

Git commit `11e05a3c4c449a46819f0030e7d105fbc154d476`.

Pinned upstream source revision from the qualified component registry.

- `include/boost/unordered/detail/foa/core.hpp` — SHA-256 `b7cbe1da71b8879658945233faaca48935d45d07be5925f77aefe19d297b76da`.

[Revision or distribution evidence](https://github.com/boostorg/unordered/tree/11e05a3c4c449a46819f0030e7d105fbc154d476)

- detail/foa/core.hpp group15 reduced hash and replicated match_word table, overflow filter, cached pow2_size_policy shift, group matching, candidate-group payload prefetch, quadratic group traversal, growth and anti-drift erase. Clyth uses bounded iteration, independent payload cleanup, a 15-row allocation per group and representationally generic typed LLVM byte compares.
- First occupied-group candidate selection, fingerprint mask, conditional payload prefetch and overflow continuation adapted from Boost.Unordered FOA. Slot and payload projection are original Clyth code.
- Upper-bit indexing and disjoint low-bit fingerprint adapted from the pow2_size_policy in Boost.Unordered; original CC displacement chain retained.
- boost::unordered_flat_map/set native controls.
- Boost.Unordered FOA grouped storage and mask probing, cached shift, prefetch, validated group/lane/payload lookup and update, available-lane insertion, anti-drift erase, and same-layout fast copy. Clyth supplies typed ownership and rollback.
- Native Boost flat Map/Set benchmark API client; it contains no translated Boost implementation.
- Candidate deltas on Boost-derived group traversal, candidate payload prefetch/projection and anti-drift erase operations. Clyth owns the fallible value/commit and private tooling code.
- Adaptations of group15 first-candidate probing, cached controls, slot erasure, copy of the grouped control array, and recover_slot anti-drift subtraction. Clyth implements the owned-key membership leaf, native row rollback, and clone ordering.
- Scanning group15 metadata and retaining slot/control layout follow the existing FOA port. Page binning and partial clone publication are original Clyth research.
- Native Boost flat Map benchmark API client using shared 64-bit key inputs.
- Uses the Boost-derived group15 controls, slot layout, probing and erasure. The clone-local storage policy and address proofs are original Clyth work.
- Uses the Boost-derived group15 controls, slot layout, probing and erasure. The clone-local storage policy and address proofs are original Clyth work.
- Uses the Boost-derived group15 controls, slot layout, probing and erasure. The clone-local storage policy and address proofs are original Clyth work.
- Uses the Boost-derived group15 controls, slot layout, probing and erasure. The clone-local storage policy and address proofs are original Clyth work.
- Uses the Boost-derived group15 controls, slot layout, probing and erasure. The clone-local storage policy and address proofs are original Clyth work.
- Native flat and node Map/Set API controls.
- Uses the Boost-derived group15 controls, slot layout, probing and erasure. The clone-local storage policy and address proofs are original Clyth work.
- Uses the Boost-derived group15 controls, slot layout, probing and erasure. The clone-local storage policy and address proofs are original Clyth work.
- Uses the Boost-derived group15 controls, slot layout, probing and erasure. The clone-local storage policy and address proofs are original Clyth work.
- Uses the Boost-derived group15 controls, slot layout, probing and erasure. The clone-local storage policy and address proofs are original Clyth work.

Files include `experimental/clone-locality/affine.in`, `experimental/clone-locality/batch.in`, `experimental/clone-locality/candidates.py`, `experimental/clone-locality/packed.in`, `experimental/clone-locality/providers.hpp`, `experimental/clone-locality/split.py`, `experimental/ordered-clone/candidate.py`, `experimental/ordered-clone/columns.py`, `experimental/ordered-clone/scoped.py`, `experimental/ordered-clone/storage.in`, `experimental/probe-reuse/layouts.py`, `experimental/probe-reuse/local-copy.in`, `experimental/probe-reuse/managed-distribution.cpp`, `experimental/storage-preservation/table.py`, `experimental/table-study/application.cpp`, `experimental/table-study/group15.clyth`, `experimental/table-study/high.clyth`, `experimental/table-study/layout-probe.clyth`, `experimental/table-study/native.cpp`, `stdlib/collections/buckets.clyth`.

[Upstream source](https://github.com/boostorg/unordered/tree/11e05a3c4c449a46819f0030e7d105fbc154d476)

## tables-emilib2

research or external control only.

License `MIT`. Huang Yuanbing and contributors; full upstream header and project notices attached.

Upstream revision: `e7c21567a8b28130c9ba290829f4220a50337877`.

Git commit `e7c21567a8b28130c9ba290829f4220a50337877`.

Pinned upstream source revision from the qualified component registry.

- `ktprime/emhash archive` — SHA-256 `d6e1248da35e3c59932859482ac617b70a4f5c0068e4bcfe4da94282fdbb7c21`.

[Revision or distribution evidence](https://github.com/ktprime/emhash/tree/e7c21567a8b28130c9ba290829f4220a50337877)

- emilib2::HashMap and HashSet (emihmap2.hpp/emihset2.hpp); build-only native controls.
- Native emilib2 Map and Set controls.
- Native API reproducer for lookup after insertion of upper-bit keys.

Files include `experimental/clone-locality/emilib-check.cpp`, `experimental/clone-locality/providers.hpp`, `experimental/table-study/native.cpp`.

[Upstream source](https://github.com/ktprime/emhash/tree/e7c21567a8b28130c9ba290829f4220a50337877)

## tables-hashbrown

research or external control only.

License `MIT OR Apache-2.0`. Copyright (c) 2016 Amanieu d'Antras and hashbrown contributors.

Upstream revision: `0.17.2 838464314d0fac9e797c9dc1da99e5a4c07c54ae`.

Git commit `838464314d0fac9e797c9dc1da99e5a4c07c54ae`.

Pinned upstream source revision from the qualified component registry.

- `src/lib.rs` — SHA-256 `66a61c94dff44a0dcb2db327029ad425beee1b6c9e689c0427024f7854ec04ee`.

[Revision or distribution evidence](https://github.com/rust-lang/hashbrown/tree/838464314d0fac9e797c9dc1da99e5a4c07c54ae)

- hashbrown 0.17.2 HashMap and HashSet, standard global allocator plus matched custom BuildHasher; no structural Clyth port.

Files include `experimental/table-study/native.rs`.

[Upstream source](https://github.com/rust-lang/hashbrown/tree/838464314d0fac9e797c9dc1da99e5a4c07c54ae)

## ffc-h

research or external control only.

License `MIT OR Apache-2.0 OR BSL-1.0`. Copyright (c) 2021 The fast_float authors Daniel Lemire (Original) João Paulo Magalhaes (Original) Koleman Nix (C Port) Contributors listed by the upstream header: Eugene Golushkov, Maksim Kita, Marcin Wojdyr, Neal Richardson, Tim Paine, Fabio Pellacini, Lénárd Szolnoki, Jan Pharago, Maya Warrier, Taha Khokhar, Anders Dalvander, Koleman Nix, Michael Grunder

Upstream revision: `7e85c6d11a0289d5eead7c1404de8203c52f8cf8`.

Git commit `7e85c6d11a0289d5eead7c1404de8203c52f8cf8`.

Pinned upstream source revision from the qualified component registry.

- `third-party/experimental/ffc/ffc.h` — SHA-256 `f2607a2f14ed4ea770cbb54ce43b395dabeed9185b8f98075023bdbf7ebce7ec`.
- `third-party/experimental/ffc/CONTRIBUTORS` — SHA-256 `bd7d29b265f68e38d80a7e0f978ce71ca5a38671b1bfe2ff50588858ca22c404`.

[Revision or distribution evidence](https://github.com/kolemannix/ffc.h/tree/7e85c6d11a0289d5eead7c1404de8203c52f8cf8)

- Amalgamated C implementation of fast_float, evaluated only as a benchmark control.
- Exercises upstream from_chars APIs and musl strtof/strtod; no translation into Kite or the Clyth library.

Files include `experimental/float-parse/parse.c`, `third-party/experimental/ffc/ffc.h`.

[Upstream source](https://github.com/kolemannix/ffc.h/tree/7e85c6d11a0289d5eead7c1404de8203c52f8cf8)

## stringzilla

production adaptation and research.

License `Apache-2.0`. Ash Vardanian and StringZilla contributors. See the original CITATION.cff, DOI 10.5281/zenodo.21472333.

Upstream revision: `v5.3.2 3cd0f9bcab97912dd36ca4ca4253f1f46b33ef8e`.

Git commit `3cd0f9bcab97912dd36ca4ca4253f1f46b33ef8e`.

Pinned upstream source revision from the qualified component registry.

- `experimental/byte-kernels/licenses/StringZilla-CITATION.cff` — SHA-256 `8f4b758e984f94a505667d6ae701ee65da196eec944ec05948c612815dcab254`.

[Revision or distribution evidence](https://github.com/ashvardanian/StringZilla/tree/3cd0f9bcab97912dd36ca4ca4253f1f46b33ef8e)

- 32-byte equality and bounded byte scan from compare/haswell.h and find/haswell.h, rewritten in portable LLVM with overlapping terminal window; no raw intrinsics copied.
- Additional midpoint comparison after endpoint filter, inspired by sz_find_haswell; checked whole-span confirmation retained.
- Calls original serial and AVX2 CPU algorithms for search, comparison, copy and fill.
- Checked long byte equality and aligned fill derived from compare/haswell.h and memory/haswell.h. Portable LLVM vector lowering and terminal overlap.
- Optional midpoint screening for a counted needle with matching ends and a distinct middle; adaptation of the multibyte filter in find/haswell.h.
- Bounded fill, compare implementation and candidate test input.

Files include `compiler/selfhost/byte_kernels.clyth`, `compiler/selfhost/llvm.clyth`, `experimental/byte-kernels/blocks.ll`, `experimental/byte-kernels/fill.ll`, `experimental/byte-kernels/kernels.c`, `experimental/byte-kernels/study.py`.

[Upstream source](https://github.com/ashvardanian/StringZilla/tree/3cd0f9bcab97912dd36ca4ca4253f1f46b33ef8e)

## zig

SDK toolchain.

License `MIT`. Zig contributors

Upstream revision: `Zig 0.16.0 SDK, archive SHA256 14e4097478f6d582f5b26c884a2fb035d5fb784b27d7fcd0925efbf13941b7ac`.

Git commit `24fdd5b7a4c1c8b5deb5b56756b9dbc8e08c86a8`.

Verified upstream Zig release tag. The installation artifact is a separately hashed deterministic local SDK repack.

- `compiler-support/zig/x86_64-linux/zig-x86_64-linux-0.16.0.tar.xz` — SHA-256 `14e4097478f6d582f5b26c884a2fb035d5fb784b27d7fcd0925efbf13941b7ac`.

[Revision or distribution evidence](https://codeberg.org/api/v1/repos/ziglang/zig/git/tags/44d9672fed001115e674fd5ddb32747ef43a7af4)

[Upstream source](https://ziglang.org/download/0.16.0/)

## musl

statically linked libc.

License `LicenseRef-musl-distribution`. Rich Felker et al.; see COPYRIGHT for the per-file exceptions and additional holders.

Upstream revision: `Zig 0.16.0 SDK, archive SHA256 14e4097478f6d582f5b26c884a2fb035d5fb784b27d7fcd0925efbf13941b7ac`.

SDK-packaged musl with a local bounded strnlen repair. The exact enclosing Zig SDK archive and libc source member pin the input; an independent musl commit was not recorded.

- `compiler-support/zig/x86_64-linux/zig-x86_64-linux-0.16.0.tar.xz` — SHA-256 `14e4097478f6d582f5b26c884a2fb035d5fb784b27d7fcd0925efbf13941b7ac`.
- `zig-x86_64-linux-0.16.0/lib/libc/musl/arch/aarch64/atomic_arch.h` — SHA-256 `68121d17f5d852fff33945d8bd70aef2d7c25f35d6932cd7d4ab4a9270881ca1`.

[Upstream source](https://musl.libc.org/)

## h2o

optional module and native benchmark.

License `MIT`. DeNA Co., Ltd.; Kazuho Oku; Fastly, Inc.; Tatsuhiro Tsujikawa and nghttp2 contributors; individual holders and years in the component notices.

Upstream revision: `8c95f0682c3ff573c8ab6451ed3587b82eb15a4d`.

Git commit `8c95f0682c3ff573c8ab6451ed3587b82eb15a4d`.

Pinned upstream source revision from the qualified component registry.

- `third-party/h2o-bench/h2o-8c95f0682c3ff573c8ab6451ed3587b82eb15a4d.tar.gz` — SHA-256 `2a30ed60b7d1a32572da188eef11570c7e402383ae2969fd9bec5ccb5aee4c4c`.

[Revision or distribution evidence](https://github.com/h2o/h2o/tree/8c95f0682c3ff573c8ab6451ed3587b82eb15a4d)

- lib/common/memory.c buffer reserve/consume.
- lib/http2/connection.c preface, settings, ping, shutdown.
- lib/http2/hpack.c dynamic header table and decoding.
- lib/http2/hpack.c request/response field validation.
- lib/http2/hpack.c integer, literal and Huffman encoding.
- lib/http2/hpack.c output table and continuation frames.
- lib/http2/frame.c frame envelope.
- lib/http2/hpack.c integer and Huffman decoder.
- absolute-priority header parsing.
- lib/http2/scheduler.c priority tree and queue.
- lib/common/socket.c nonblocking read and write cursor.
- lib/http2/connection.c and stream.c flow control and stream lifecycle.
- HPACK static table, Huffman decode and bit-length tables (nghttp2/Fastly credit).
- lib/common/timerwheel.c intrusive timers.

Files include `packages/native/h2o/block.clyth`, `packages/native/h2o/buffer.clyth`, `packages/native/h2o/connection.clyth`, `packages/native/h2o/dynamic.clyth`, `packages/native/h2o/encode.clyth`, `packages/native/h2o/flatten.clyth`, `packages/native/h2o/frame.clyth`, `packages/native/h2o/hpack.clyth`, `packages/native/h2o/priority.clyth`, `packages/native/h2o/scheduler.clyth`, `packages/native/h2o/socket.clyth`, `packages/native/h2o/streams.clyth`, `packages/native/h2o/tables.clyth`, `packages/native/h2o/timerwheel.clyth`.

[Upstream source](https://github.com/h2o/h2o/tree/8c95f0682c3ff573c8ab6451ed3587b82eb15a4d)

## yyjson

frozen reference and optional comparator.

License `MIT`. Copyright (c) 2020 YaoYuan <ibireme@gmail.com>

Upstream revision: `8b4a38dc994a110abaec8a400615567bd996105f`.

Git commit `8b4a38dc994a110abaec8a400615567bd996105f`.

Pinned upstream source revision from the qualified component registry.

- `ecosystem/upstream/yyjson/src/yyjson.c` — SHA-256 `ac2e9bbb2e2d9149d90878d40506a1d624fa0b33c979a11b61075c54782c6d6a`.
- `ecosystem/upstream/yyjson/src/yyjson.h` — SHA-256 `175867c5493a5df648cec566717fa1c29aa2f6096f5f0cf1efad0b65e1f6d7b3`.

[Revision or distribution evidence](https://github.com/ibireme/yyjson/tree/8b4a38dc994a110abaec8a400615567bd996105f)

- Calls yyjson public C API; independent Clyth adapter.
- Changes storage of the older yyjson port; includes context from that port.

Files include `ecosystem/experiments/json-lazy-storage.patch`, `optional/yyjson/binding.c`.

[Upstream source](https://github.com/ibireme/yyjson/tree/8b4a38dc994a110abaec8a400615567bd996105f)

## raylib

Historical native reference, SDK-private CDB presenter, and independently versioned optional native Clyth raycore ports.

License `Zlib`. Copyright (c) 2013-2024 Ramon Santamaria (@raysan5)

Upstream revision: `c1ab645ca298a2801097931d1079b10ff7eb9df8`.

Git commit `c1ab645ca298a2801097931d1079b10ff7eb9df8`.

Pinned upstream source revision from the qualified component registry.

- `ecosystem/upstream/raylib/src/rcore.c` — SHA-256 `cb8d42cb286e9c5fa1666296b3e82d28d4e39469bd588c9b3643ad3564a98d9e`.
- `ecosystem/upstream/raylib/src/rtextures.c` — SHA-256 `300f788ffb01e39463a4fca05ecc5970ba1f60420bac9f92e9cc9029cc304c81`.

[Revision or distribution evidence](https://github.com/raysan5/raylib/tree/c1ab645ca298a2801097931d1079b10ff7eb9df8)

- raymath Clamp and rshapes point/rectangle, point/circle and rectangle intersection, adapted to widened logical pixel arithmetic.
- rtextures RGBA packing, integer ColorAlphaBlend, ImageDrawLine and clipped rectangle filling, adapted to a native owned Clyth RGBA canvas.
- rtext GetCodepointNext adapted to counted strings and bounds checks.
- rtext LoadFontDefault bitmap and widths, GetGlyphIndex and DrawTextEx layout, adapted to prepacked rows and a software pixel surface.
- LoadFontDefault default glyph atlas rectangle placement and integer gathering for regeneration of the data port.

Files include `packages/incubator/raycore/canvas.clyth`, `packages/incubator/raycore/font.clyth`, `packages/incubator/raycore/geometry.clyth`, `packages/incubator/raycore/tests/glyph-data.py`, `packages/incubator/raycore/text.clyth`.

[Upstream source](https://github.com/raysan5/raylib/tree/c1ab645ca298a2801097931d1079b10ff7eb9df8)

## openssl

Native HTTP reference dependency and optional static TLS channel of clythp. The pinned OpenSSL source retains its complete original notices. Registry HTTP, package validation and transactions are independent Clyth code.

License `Apache-2.0`. The OpenSSL Project authors and contributors

Upstream revision: `openssl-openssl-3.5.9`.

Git commit `45e844fa2a14ec92d146bd8f5778ac130b6625fb`.

Upstream release tag resolved to this commit.

- `third-party/h2o-bench/openssl-3.5.9.tar.gz` — SHA-256 `796831ec533bf41998eaaee9d632d921b8a69f57394fa4086ff01a941113d26d`.

[Revision or distribution evidence](https://api.github.com/repos/openssl/openssl/commits/openssl-3.5.9)

[Upstream source](https://github.com/openssl/openssl/tree/openssl-3.5.9)

## zlib-benchmark

native HTTP reference dependency; archive carries the complete original source notices.

License `Zlib`. Jean-loup Gailly and Mark Adler

Upstream revision: `zlib-1.3.1`.

Git commit `51b7f2abdade71cd9bb0e7a373ef2610ec6f9daf`.

Upstream release tag resolved to this commit.

- `third-party/h2o-bench/zlib-1.3.1.tar.gz` — SHA-256 `17e88863f3600672ab49182f217281b6fc4d3c762bde361935e436a95214d05c`.

[Revision or distribution evidence](https://api.github.com/repos/madler/zlib/commits/v1.3.1)

[Upstream source](https://github.com/madler/zlib/tree/v1.3.1)

## tables-emhash8

research or external control only.

License `MIT`. Copyright (c) 2021-2026 Huang Yuanbing & bailuzhou AT 163.com Copyright (c) 2019-2026 Huang Yuanbing & bailuzhou AT 163.com (config.hpp)

Upstream revision: `e7c21567a8b28130c9ba290829f4220a50337877`.

Git commit `e7c21567a8b28130c9ba290829f4220a50337877`.

Pinned upstream source revision from the qualified component registry.

- `ktprime/emhash archive` — SHA-256 `d6e1248da35e3c59932859482ac617b70a4f5c0068e4bcfe4da94282fdbb7c21`.

[Revision or distribution evidence](https://github.com/ktprime/emhash/tree/e7c21567a8b28130c9ba290829f4220a50337877)

- Native emhash8 dense-pairs Map and Set controls.

Files include `experimental/clone-locality/providers.hpp`.

[Upstream source](https://github.com/ktprime/emhash/tree/e7c21567a8b28130c9ba290829f4220a50337877)

## tables-abseil

research or external control only.

License `Apache-2.0`. The Abseil Authors (AUTHORS lists Google Inc.)

Upstream revision: `255c84dadd029fd8ad25c5efb5933e47beaa00c7`.

Git commit `255c84dadd029fd8ad25c5efb5933e47beaa00c7`.

Pinned upstream source revision from the qualified component registry.

- `absl/container/internal/raw_hash_set.h` — SHA-256 `d713db869b3e9e5739f541e187f134ec5df4c82b4f6a68ae816a47a540fc3f53`.

[Revision or distribution evidence](https://github.com/abseil/abseil-cpp/tree/255c84dadd029fd8ad25c5efb5933e47beaa00c7)

- Native Abseil flat_hash_map and flat_hash_set controls.

Files include `experimental/clone-locality/providers.hpp`.

[Upstream source](https://github.com/abseil/abseil-cpp/tree/255c84dadd029fd8ad25c5efb5933e47beaa00c7)

## monocypher-blake2b

Optional experimental unkeyed source-package integrity digest. Original C source is an offline test oracle.

License `BSD-2-Clause`. 2017-2020 Loup Vaillant

Upstream revision: `0d85f98c9d9b0227e42cf795cb527dff372b40a4`.

Git commit `0d85f98c9d9b0227e42cf795cb527dff372b40a4`.

Pinned upstream source revision from the qualified component registry.

- `ecosystem/upstream/monocypher/monocypher.c` — SHA-256 `02174117935699d418443c75a558a287deb06ef8cf7c1adced61d9047d2f323d`.
- `ecosystem/upstream/monocypher/monocypher.h` — SHA-256 `fcaf6ed771358bb4f40fba016f6518ae86ec02b1b877d2cc35ad92d3a26fd7b3`.

[Revision or distribution evidence](https://github.com/LoupVaillant/Monocypher/tree/0d85f98c9d9b0227e42cf795cb527dff372b40a4)

- Unkeyed BLAKE2b compression, IV and message permutations adapted from src/monocypher.c. Counted input and fixed 32-byte digest output are Clyth adaptations.

Files include `packages/incubator/digest/digest.clyth`.

[Upstream source](https://github.com/LoupVaillant/Monocypher/tree/0d85f98c9d9b0227e42cf795cb527dff372b40a4)

## raygui

SDK-private CDB presenter and independently versioned optional native Clyth raycore controls.

License `Zlib`. Copyright (c) 2014-2023 Ramon Santamaria (@raysan5)

Upstream revision: `25c8c65a6e5f0f4d4b564a0343861898c6f2778b`.

Git commit `25c8c65a6e5f0f4d4b564a0343861898c6f2778b`.

Pinned upstream source revision from the qualified component registry.

- `sources/raygui/src/raygui.h` — SHA-256 `36491f2067a5ff18e366f950dde2945bbcf9f75c1ab560ff9c8ca3ab6c7d0145`.

[Revision or distribution evidence](https://github.com/raysan5/raygui/tree/25c8c65a6e5f0f4d4b564a0343861898c6f2778b)

- GuiButton interaction, GetTextBounds, GuiListViewEx scrolling, row hit testing, and GetTextIcon adapted to explicit caller-provided input and style.

Files include `packages/incubator/raycore/controls.clyth`.

[Upstream source](https://github.com/raysan5/raygui/tree/25c8c65a6e5f0f4d4b564a0343861898c6f2778b)

## gui-sdl2

optional GUI adapter only.

License `Zlib`. Copyright (C) 1997-2025 Sam Lantinga <slouken@libsdl.org>

Upstream revision: `98d1f3a45aae568ccd6ed5fec179330f47d4d356`.

Git commit `98d1f3a45aae568ccd6ed5fec179330f47d4d356`.

Pinned upstream source revision from the qualified component registry.

- `sources/sdl2/SDL.h` — SHA-256 `952e89e1dc4e0dd1a7bea6a153df632b8cdb6e433a9b3b0702c5ffe15b9b9360`.

[Revision or distribution evidence](https://github.com/libsdl-org/SDL/tree/98d1f3a45aae568ccd6ed5fec179330f47d4d356)

- Window, input, OpenGL context and allocator callbacks, dynamic host dependency. Development and runtime packages supplied by Alpine.

[Upstream source](https://github.com/libsdl-org/SDL/tree/98d1f3a45aae568ccd6ed5fec179330f47d4d356)

## gui-msf-gif

optional GUI adapter only.

License `MIT OR Unlicense`. Copyright (c) 2021 Miles Fogle

Upstream revision: `raylib copy at c1ab645ca298a2801097931d1079b10ff7eb9df8`.

Git commit `c1ab645ca298a2801097931d1079b10ff7eb9df8`.

Pinned upstream source revision from the qualified component registry.

- `sources/raylib/src/external/msf_gif.h` — SHA-256 `bcf1fe3591fb9ea0e375c448dcc02fa4471fe3b143f7bab9ac0847afcf6807d0`.

[Revision or distribution evidence](https://github.com/raysan5/raylib/tree/c1ab645ca298a2801097931d1079b10ff7eb9df8/src/external)

- GIF screenshot/recording support in upstream rcore.

[Upstream source](https://github.com/raysan5/raylib/tree/c1ab645ca298a2801097931d1079b10ff7eb9df8/src/external)

## gui-sdefl

optional GUI adapter only.

License `MIT OR Unlicense`. Copyright (c) 2020-2023 Micha Mettke

Upstream revision: `raylib copy at c1ab645ca298a2801097931d1079b10ff7eb9df8`.

Git commit `c1ab645ca298a2801097931d1079b10ff7eb9df8`.

Pinned upstream source revision from the qualified component registry.

- `sources/raylib/src/external/sdefl.h` — SHA-256 `089a9a9e119e54ec02a6e87d904cb0c707fbfb2a6ecca3506ce80bc9e755c241`.
- `sources/raylib/src/external/sinfl.h` — SHA-256 `eb884c9e7188f05c5003a3add47c0b014647135310a7ae1fec4705ef2d203185`.

[Revision or distribution evidence](https://github.com/raysan5/raylib/tree/c1ab645ca298a2801097931d1079b10ff7eb9df8/src/external)

- Deflate and inflate in upstream rcore.

[Upstream source](https://github.com/raysan5/raylib/tree/c1ab645ca298a2801097931d1079b10ff7eb9df8/src/external)

## gui-stb

optional GUI adapter only.

License `MIT OR Unlicense`. Copyright (c) 2017 Sean Barrett

Upstream revision: `raylib copy at c1ab645ca298a2801097931d1079b10ff7eb9df8`.

Git commit `c1ab645ca298a2801097931d1079b10ff7eb9df8`.

Pinned upstream source revision from the qualified component registry.

- `sources/raylib/src/external/stb_image.h` — SHA-256 `594c2fe35d49488b4382dbfaec8f98366defca819d916ac95becf3e75f4200b3`.
- `sources/raylib/src/external/stb_image_resize2.h` — SHA-256 `75eaf304de3b578f66023bd9182cfd33fb57bf2f74c86263219de0b0e02fe6b4`.
- `sources/raylib/src/external/stb_image_write.h` — SHA-256 `cbd5f0ad7a9cf4468affb36354a1d2338034f2c12473cf1a8e32053cb6914a05`.
- `sources/raylib/src/external/stb_perlin.h` — SHA-256 `17e688447a02776fe667e0b6a5d1155bf85c827a83f787ae2d44f57699274960`.
- `sources/raylib/src/external/stb_rect_pack.h` — SHA-256 `6388366a30de57c1b4c29b6eed4ed1c7d758fc1443d2dd95cfce943370bb3aa1`.
- `sources/raylib/src/external/stb_truetype.h` — SHA-256 `ecd30b05e0dd4fea3a13c26810dd9e1992dc379049482c393d5a19e6b5090aab`.

[Revision or distribution evidence](https://github.com/raysan5/raylib/tree/c1ab645ca298a2801097931d1079b10ff7eb9df8/src/external)

- Image read/write and resize, perlin noise, rectangle packing and font rasterization in upstream texture and text translation units.

[Upstream source](https://github.com/raysan5/raylib/tree/c1ab645ca298a2801097931d1079b10ff7eb9df8/src/external)

## gui-qoi

optional GUI adapter only.

License `MIT`. Copyright (c) 2021 Dominic Szablewski

Upstream revision: `raylib copy at c1ab645ca298a2801097931d1079b10ff7eb9df8`.

Git commit `c1ab645ca298a2801097931d1079b10ff7eb9df8`.

Pinned upstream source revision from the qualified component registry.

- `sources/raylib/src/external/qoi.h` — SHA-256 `be17cb4ea880327f430107169d2df09e3ce82124a194f35358cef74bcc5a9ed7`.

[Revision or distribution evidence](https://github.com/raysan5/raylib/tree/c1ab645ca298a2801097931d1079b10ff7eb9df8/src/external)

- QOI encode/decode in upstream texture code. License text retrieved at qoi revision ffb2d2cb74a1de60819b21b939f7209aa53e91c1.

[Upstream source](https://github.com/raysan5/raylib/tree/c1ab645ca298a2801097931d1079b10ff7eb9df8/src/external)

## gui-glad

optional GUI adapter only.

License `MIT AND Apache-2.0`. Copyright (c) 2013-2022 David Herberth Copyright (c) 2008-2018 The Khronos Group Inc. Copyright (c) 2013-2020 The Khronos Group Inc.

Upstream revision: `raylib copy at c1ab645ca298a2801097931d1079b10ff7eb9df8`.

Git commit `c1ab645ca298a2801097931d1079b10ff7eb9df8`.

Pinned upstream source revision from the qualified component registry.

- `sources/raylib/src/external/glad.h` — SHA-256 `220b47282d4aee2c9cd2cba21943c29c0684f1bd489ff66d36d7ea1d2e9418c3`.

[Revision or distribution evidence](https://github.com/raysan5/raylib/tree/c1ab645ca298a2801097931d1079b10ff7eb9df8/src/external)

- OpenGL function loader and Khronos declarations. Generator source and specification licenses from upstream glad v2.0.0 dcc4f69620ce15e3d40b3e8d907d293bd297dbe1; exact generated header is pinned in the raylib tree.

[Upstream source](https://github.com/raysan5/raylib/tree/c1ab645ca298a2801097931d1079b10ff7eb9df8/src/external)

## gui-rprand

optional GUI adapter only.

License `Zlib AND CC0-1.0`. Copyright (c) 2023 Ramon Santamaria (@raysan5) David Blackman and Sebastiano Vigna, xoshiro128** Sebastiano Vigna, SplitMix64

Upstream revision: `raylib copy at c1ab645ca298a2801097931d1079b10ff7eb9df8`.

Git commit `c1ab645ca298a2801097931d1079b10ff7eb9df8`.

Pinned upstream source revision from the qualified component registry.

- `sources/raylib/src/external/rprand.h` — SHA-256 `52449d9a7fd1f2810470ed7db6528d12472f77e685a53105277e3ed24dd5f2d7`.

[Revision or distribution evidence](https://github.com/raysan5/raylib/tree/c1ab645ca298a2801097931d1079b10ff7eb9df8/src/external)

- Pseudorandom generator in upstream raylib core. Original algorithm credits retained in the header and the companion.

[Upstream source](https://github.com/raysan5/raylib/tree/c1ab645ca298a2801097931d1079b10ff7eb9df8/src/external)

## gui-rl-gputex

optional GUI adapter only.

License `Zlib`. Copyright (c) 2013-2022 Ramon Santamaria (@raysan5)

Upstream revision: `raylib copy at c1ab645ca298a2801097931d1079b10ff7eb9df8`.

Git commit `c1ab645ca298a2801097931d1079b10ff7eb9df8`.

Pinned upstream source revision from the qualified component registry.

- `sources/raylib/src/external/rl_gputex.h` — SHA-256 `47eb4b4d0e12cacdb3f48296ef799107ef7d43c88cd8e963302e73ac9479d2f3`.

[Revision or distribution evidence](https://github.com/raysan5/raylib/tree/c1ab645ca298a2801097931d1079b10ff7eb9df8/src/external)

- GPU texture container format helpers included by upstream rtextures.

[Upstream source](https://github.com/raysan5/raylib/tree/c1ab645ca298a2801097931d1079b10ff7eb9df8/src/external)

## go-editor-runtime

packaged editor tooling.

License `BSD-3-Clause`. Copyright 2009 The Go Authors. All rights reserved.

Upstream revision: `go1.26.8`.

Git commit `c293dd49cbe25e1fe8d97d94a5cb618e7b6d831e`.

Official Go tag verified; representative source file read at the peeled revision.

- `src/runtime/malloc.go` — SHA-256 `67e74184452cc6cb5bedee04fbbd6f395822e1cffbb4f91ad4a484796d7f021f`.

[Revision or distribution evidence](https://go.googlesource.com/go/+/refs/tags/go1.26.8?format=JSON)

- Go runtime and standard packages linked into the separately distributed clyth-lsp binary. The compiler seed is also built using Go. The application allocator and production self-hosted frontend do not link the Go runtime.

[Upstream source](https://go.googlesource.com/go/+/refs/tags/go1.26.8/)

## mbedtls-sha256

Optional native Clyth incremental SHA-256 package for public data. Original C files and portable-build support headers are used only by the offline differential test.

License `Apache-2.0`. The Mbed TLS Contributors

Upstream revision: `068ff080b369adfac81509f9b57b2afabaf82dc5`.

Git commit `068ff080b369adfac81509f9b57b2afabaf82dc5`.

Pinned upstream source revision from the qualified component registry.

- `ecosystem/upstream/mbedtls/library/alignment.h` — SHA-256 `e97b8844abfadc4cc2fecce5b040d58cd53f549c42712205a267e00e372efd3d`.
- `ecosystem/upstream/mbedtls/library/common.h` — SHA-256 `adfd493f8ecb11f87f7e75f270a97cbd05d1902345ef32db51d39c076e4f8fde`.

[Revision or distribution evidence](https://github.com/Mbed-TLS/mbedtls/tree/068ff080b369adfac81509f9b57b2afabaf82dc5)

- Initial state, round constants, portable SHA-256 message expansion and compression, incremental buffering and final big-endian padding adapted from library/sha256.c. Checked slice updates, context lifecycle and hexadecimal output are original Clyth.
- Portable SHA-256 round constants, compression, padding and incremental buffering from library/sha256.c, with original Clyth fixed secret storage.

Files include `packages/incubator/sha256/sha256.clyth`, `packages/incubator/tlskeys/secret_sha.clyth`.

[Upstream source](https://github.com/Mbed-TLS/mbedtls/tree/068ff080b369adfac81509f9b57b2afabaf82dc5)

## mbedtls-hkdf

Native HKDF experiment; pinned C file is a source reference only.

License `Apache-2.0`. The Mbed TLS Contributors

Upstream revision: `068ff080b369adfac81509f9b57b2afabaf82dc5`.

Git commit `068ff080b369adfac81509f9b57b2afabaf82dc5`.

Pinned upstream source revision from the qualified component registry.

- `ecosystem/upstream/mbedtls/library/hkdf.c` — SHA-256 `c23ddf951e5037cf279a8974a6b228711ecdc0e7ada33b0eb3937f540079391c`.

[Revision or distribution evidence](https://github.com/Mbed-TLS/mbedtls/blob/068ff080b369adfac81509f9b57b2afabaf82dc5/library/hkdf.c)

- Extract and Expand from library/hkdf.c; Clyth owns the fixed buffers and encodes the TLS 1.3 HKDF label.

Files include `packages/incubator/tlskeys/keys.clyth`.

[Upstream source](https://github.com/Mbed-TLS/mbedtls/blob/068ff080b369adfac81509f9b57b2afabaf82dc5/library/hkdf.c)

## monocypher-ietf-aead

Experimental native Clyth TLS 1.3 record protection. The pinned C implementation is reference material.

License `BSD-2-Clause`. 2017-2020 Loup Vaillant

Upstream revision: `0d85f98c9d9b0227e42cf795cb527dff372b40a4`.

Git commit `0d85f98c9d9b0227e42cf795cb527dff372b40a4`.

Pinned upstream source revision from the qualified component registry.

- `ecosystem/upstream/monocypher/monocypher.c` — SHA-256 `02174117935699d418443c75a558a287deb06ef8cf7c1adced61d9047d2f323d`.
- `ecosystem/upstream/monocypher/monocypher.h` — SHA-256 `fcaf6ed771358bb4f40fba016f6518ae86ec02b1b877d2cc35ad92d3a26fd7b3`.

[Revision or distribution evidence](https://github.com/LoupVaillant/Monocypher/tree/0d85f98c9d9b0227e42cf795cb527dff372b40a4)

- ChaCha20 rounds, IETF block layout, Poly1305 clamping, full-block multiplication and final reduction adapted from src/monocypher.c; Clyth provides managed secret storage and checked TLS record composition.

Files include `packages/incubator/tlsrecords/cipher.clyth`.

[Upstream source](https://github.com/LoupVaillant/Monocypher/tree/0d85f98c9d9b0227e42cf795cb527dff372b40a4)

## monocypher-x25519

Native experimental Clyth port; the upstream C source is only a differential testing oracle.

License `BSD-2-Clause`. 2017-2020 Loup Vaillant Daniel J. Bernstein (SUPERCOP ref10 X25519 implementation)

Upstream revision: `0d85f98c9d9b0227e42cf795cb527dff372b40a4`.

Git commit `0d85f98c9d9b0227e42cf795cb527dff372b40a4`.

Pinned upstream source revision from the qualified component registry.

- `ecosystem/upstream/monocypher/monocypher.c` — SHA-256 `02174117935699d418443c75a558a287deb06ef8cf7c1adced61d9047d2f323d`.
- `ecosystem/upstream/monocypher/monocypher.h` — SHA-256 `fcaf6ed771358bb4f40fba016f6518ae86ec02b1b877d2cc35ad92d3a26fd7b3`.

[Revision or distribution evidence](https://github.com/LoupVaillant/Monocypher/tree/0d85f98c9d9b0227e42cf795cb527dff372b40a4)

- Monocypher/ref10 radix-25.5 field arithmetic, carry order, masked swaps, inversion chain and Montgomery ladder from src/monocypher.c; SecretBytes storage and checked TLS boundary are Clyth adaptations.

Files include `packages/incubator/x25519/x25519.clyth`.

[Upstream source](https://github.com/LoupVaillant/Monocypher/tree/0d85f98c9d9b0227e42cf795cb527dff372b40a4)

## mbedtls-x509-profile

Optional native public-key certificate verifier for a locally pinned RSA anchor, a bounded intermediate path and TLS 1.3 server CertificateVerify. C sources are provenance and differential references only.

License `Apache-2.0`. The Mbed TLS Contributors

Upstream revision: `068ff080b369adfac81509f9b57b2afabaf82dc5`.

Git commit `068ff080b369adfac81509f9b57b2afabaf82dc5`.

Pinned upstream source revision from the qualified component registry.

- `ecosystem/upstream/mbedtls/library/asn1parse.c` — SHA-256 `d7d4ab84977626f3cb741ec6d606591f1665defad6d8c17e1c957022803d3ded`.
- `ecosystem/upstream/mbedtls/library/x509_crt.c` — SHA-256 `3b484debf0811babaa87450f689e38d7ed60257193c67bbe78f2c89d4226b027`.

[Revision or distribution evidence](https://github.com/Mbed-TLS/mbedtls/tree/068ff080b369adfac81509f9b57b2afabaf82dc5)

- DER tag and definite-length traversal adapted from asn1parse.c. The explicit direct-issuer admission policy, endpoint matching and API are original Clyth.
- Montgomery limb multiply/reduction and PKCS#1 v1.5/PSS verification including MGF1 adapted for fixed public exponents and SHA-256. Public-input workspace and fixed-width admission are original Clyth.

Files include `packages/incubator/x509/certificate.clyth`, `packages/incubator/x509/rsa.clyth`.

[Upstream source](https://github.com/Mbed-TLS/mbedtls/tree/068ff080b369adfac81509f9b57b2afabaf82dc5)

## gui-inter-fonts

GUI studio renderer font resource.

License `OFL-1.1`. Copyright (c) 2016 The Inter Project Authors

Upstream revision: `v4.1`.

Git commit `e3a3d4c57d5ecc01453a575621882a384c1995a3`.

Upstream release tag resolved to this commit. The separately hashed TTF files are the actual distributed font builds.

- `packages/incubator/gui/fonts/Inter-Regular.ttf` — SHA-256 `40d692fce188e4471e2b3cba937be967878f631ad3ebbbdcd587687c7ebe0c82`.
- `packages/incubator/gui/fonts/Inter-SemiBold.ttf` — SHA-256 `78a843fade9d4612a5567302fb595b56976eb5fcebf4fea5a5912d638bafcde3`.

[Revision or distribution evidence](https://api.github.com/repos/rsms/inter/commits/v4.1)

- Unmodified TTF files distributed from rsms-inter-fonts-4.1-3.fc44. Used for presentation; no font code enters the compiler or application.

[Upstream source](https://github.com/rsms/inter/tree/v4.1)

## gui-liberation-mono

GUI studio renderer font resource.

License `OFL-1.1`. Digitized data copyright (c) 2010 Google Corporation, reserved font names Arimo, Tinos and Cousine Copyright (c) 2012 Red Hat, Inc., reserved font name Liberation

Upstream revision: `2.1.5`.

Git commit `4b0192046158094654e865245832c66d2104219e`.

Upstream release tag resolved to this commit. The separately hashed TTF files are the actual distributed font builds.

- `packages/incubator/gui/fonts/LiberationMono-Regular.ttf` — SHA-256 `f2b83c763e8afd21709333370bed4774337fae82267937e2b5aea7e2fbd922c1`.

[Revision or distribution evidence](https://api.github.com/repos/liberationfonts/liberation-fonts/commits/2.1.5)

- Unmodified TTF files distributed from liberation-mono-fonts-2.1.5-15.fc44. Used for presentation; no font code enters the compiler or application.

[Upstream source](https://github.com/liberationfonts/liberation-fonts/tree/2.1.5)

## Shipped compiler and standard library

The release driver ships native Clyth collections. Boost group15 control, probing, overflow and erasure techniques combine with CC payload and copy lineage. The private scalar mixer credits unordered_dense and wyhash. STC informed short-string lexical storage; StringZilla informed selected search and memory operations. Kite lookup fusion, logical/physical clone placement, allocation and bounds reasoning are independently implemented. The production native sorting machinery is independently implemented. Tests using external sorting or table code are tracked separately. See THIRD_PARTY_PROVENANCE.md and the individual source headers.

## Native JSON and references

The native JSON implementation is original. yyjson is a differential testing oracle. The pinned M*LIB, Glidesort, Rust sort and Quadsort references and other experimental ports carry the recorded upstream terms wherever their source is present.

## Compiler tooling dependencies

The private Zig 0.16.0 SDK includes LLVM, Clang and LLD 21.1.0, zlib 1.3.1 and Zstandard 1.5.2. ExternalLicenses.json/sdkBuildDependencies and licenses/zig-embedded/ preserve exact notices, versions and hashes; the Zig binary SDK and source archive pins differ. These belong to the toolchain. Clyth applications use the SDK’s musl foundation and mimalloc; the standalone LSP additionally links the Go runtime.

## Private desktop runtime

Only the CDB desktop presenter ships the separately qualified Alpine runtime closure: GCC runtime libraries with the GCC runtime exception, libbsd, libdrm, libmd, libX11, libXau, libxcb, libXdmcp, libXext, Mesa, musl, SDL2 and zlib. licenses/desktop-publication/ExternalLicenses.json identifies the exact Alpine source commits, archive URLs/hashes, named libraries and their SHA-256 digests. Full upstream notices and the matching source release accompany the desktop package; licenses/desktop-publication/notices/ is copied verbatim from the qualified SDK. The src/runtime scope in that manifest distinguishes source-package terms from terms on the linked files.

## Generated application notices

The public clythc driver combines core notices with those on each explicitly bound Clyth module or supplied native object. The production registry and existing compiler license input remain byte-for-byte frozen. Run the core license audit in scripts/audit-licenses.py for maintained-source and adjacent fixture attribution.

## Embedded build toolchain — LLVM

LLVM contributors. License `Apache-2.0 WITH LLVM-exception`. Source version `21.1.0`, tag commit `3623fe661ae35c6c80ac221f14d85be76aa870f1`. The enclosing zig-bootstrap archive SHA-256 is `2a8266a4205772ef40838c8cbdf14875855a515ff3adf89b49c2d2ae93613d10`. The retained original [llvm/LICENSE.TXT](licenses/zig-embedded/LLVM-LICENSE.txt) has SHA-256 `8d85c1057d742e597985c7d4e6320b015a9139385cff4cbae06ffc0ebe89afee`. [Upstream repository](https://github.com/llvm/llvm-project).

## Embedded build toolchain — Clang

LLVM/Clang contributors. License `Apache-2.0 WITH LLVM-exception`. Source version `21.1.0`, tag commit `3623fe661ae35c6c80ac221f14d85be76aa870f1`. The enclosing zig-bootstrap archive SHA-256 is `2a8266a4205772ef40838c8cbdf14875855a515ff3adf89b49c2d2ae93613d10`. The retained original [clang/LICENSE.TXT](licenses/zig-embedded/Clang-LICENSE.txt) has SHA-256 `ebcd9bbf783a73d05c53ba4d586b8d5813dcdf3bbec50265860ccc885e606f47`. [Upstream repository](https://github.com/llvm/llvm-project).

## Embedded build toolchain — LLD

LLVM/LLD contributors. License `Apache-2.0 WITH LLVM-exception`. Source version `21.1.0`, tag commit `3623fe661ae35c6c80ac221f14d85be76aa870f1`. The enclosing zig-bootstrap archive SHA-256 is `2a8266a4205772ef40838c8cbdf14875855a515ff3adf89b49c2d2ae93613d10`. The retained original [lld/LICENSE.TXT](licenses/zig-embedded/LLD-LICENSE.txt) has SHA-256 `f7891568956e34643eb6a0db1462db30820d40d7266e2a78063f2fe233ece5a0`. [Upstream repository](https://github.com/llvm/llvm-project).

## Embedded build toolchain — zlib

Jean-loup Gailly and Mark Adler. License `Zlib`. Source version `1.3.1`, tag commit `51b7f2abdade71cd9bb0e7a373ef2610ec6f9daf`. The enclosing zig-bootstrap archive SHA-256 is `2a8266a4205772ef40838c8cbdf14875855a515ff3adf89b49c2d2ae93613d10`. The retained original [zlib/LICENSE](licenses/zig-embedded/zlib-LICENSE.txt) has SHA-256 `845efc77857d485d91fb3e0b884aaa929368c717ae8186b66fe1ed2495753243`. [Upstream repository](https://github.com/madler/zlib).

## Embedded build toolchain — zstd

Meta Platforms, Inc. and affiliates. License `BSD-3-Clause`. Source version `1.5.2`, tag commit `e47e674cd09583ff0503f0f6defd6d23d8b718d3`. The enclosing zig-bootstrap archive SHA-256 is `2a8266a4205772ef40838c8cbdf14875855a515ff3adf89b49c2d2ae93613d10`. The retained original [zstd/LICENSE](licenses/zig-embedded/zstd-LICENSE.txt) has SHA-256 `2c1a7fa704df8f3a606f6fc010b8b5aaebf403f3aeec339a12048f1ba7331a0b`. [Upstream repository](https://github.com/facebook/zstd).

## Private desktop runtime — gcc

Free Software Foundation, Inc., and GCC contributors. Distribution version `14.2.0-r6`. License `GPL-3.0-or-later WITH GCC-exception-3.1 (libgcc and libstdc++ runtime); full source notices included`. The Alpine recipe revision is `fbf60319be3bbaf6dd32ef55cc6fb7189e05c266`. The upstream input is pinned by its archive, `gcc-14.2.0.tar.xz`, SHA-512 `932bdef0cda94bacedf452ab17f103c0cb511ff2cec55e9112fc0328cbf1d803b42595728ea7b200e0a057c03e85626f937012e49a7515bc5dd256b2bf4bc396`. [Source archive](https://distfiles.alpinelinux.org/distfiles/v3.22/gcc-14.2.0.tar.xz) · [Alpine recipe](https://raw.githubusercontent.com/alpinelinux/aports/fbf60319be3bbaf6dd32ef55cc6fb7189e05c266/main/gcc/APKBUILD) · [Complete holder notices by source file](licenses/desktop-publication/notices/gcc/source-header-notices.json).

## Private desktop runtime — libbsd

Guillem Jover, the Regents of the University of California and other file-specific holders. Distribution version `0.12.2-r0`. License `BSD-3-Clause`. The Alpine recipe revision is `02365e78d654a7beb23fd35d7d69f4a649009ede`. The upstream input is pinned by its archive, `libbsd-0.12.2.tar.xz`, SHA-512 `ce43e4f0486d5f00d4a8119ee863eaaa2f968cae4aa3d622976bb31ad601dfc565afacef7ebade5eba33fff1c329b5296c6387c008d1e1805d878431038f8b21`. [Source archive](https://distfiles.alpinelinux.org/distfiles/v3.22/libbsd-0.12.2.tar.xz) · [Alpine recipe](https://raw.githubusercontent.com/alpinelinux/aports/02365e78d654a7beb23fd35d7d69f4a649009ede/main/libbsd/APKBUILD) · [Complete holder notices by source file](licenses/desktop-publication/notices/libbsd/source-header-notices.json).

## Private desktop runtime — libdrm

Tungsten Graphics, Inc. and other libdrm contributors. Distribution version `2.4.124-r0`. License `MIT`. The Alpine recipe revision is `b8caec52f2b5014431a3ac8e53e37414ec9836e4`. The upstream input is pinned by its archive, `drm-libdrm-2.4.124.tar.gz`, SHA-512 `448178e7ac3f9228fc9defeeafe3cf03e0d0651372660392879795067c86e937a02c5375b805b0c7daa6825a496a36ce65871457ee8d87635c8c26d2ebaae65d`. [Source archive](https://distfiles.alpinelinux.org/distfiles/v3.22/drm-libdrm-2.4.124.tar.gz) · [Alpine recipe](https://raw.githubusercontent.com/alpinelinux/aports/b8caec52f2b5014431a3ac8e53e37414ec9836e4/main/libdrm/APKBUILD) · [Complete holder notices by source file](licenses/desktop-publication/notices/libdrm/source-header-notices.json).

## Private desktop runtime — libmd

Guillem Jover and other file-specific holders. Distribution version `1.1.0-r0`. License `BSD-3-Clause AND BSD-2-Clause AND ISC AND Beerware AND Public Domain`. The Alpine recipe revision is `73e716067b9edc32c4cc7818cb7d206e57fdde15`. The upstream input is pinned by its archive, `libmd-1.1.0.tar.xz`, SHA-512 `5d0da3337038e474fae7377bbc646d17214e72dc848a7aadc157f49333ce7b5ac1456e45d13674bd410ea08477c6115fc4282fed6c8e6a0bf63537a418c0df96`. [Source archive](https://distfiles.alpinelinux.org/distfiles/v3.22/libmd-1.1.0.tar.xz) · [Alpine recipe](https://raw.githubusercontent.com/alpinelinux/aports/73e716067b9edc32c4cc7818cb7d206e57fdde15/main/libmd/APKBUILD) · [Complete holder notices by source file](licenses/desktop-publication/notices/libmd/source-header-notices.json).

## Private desktop runtime — libx11

The Open Group and the other Xlib copyright holders. Distribution version `1.8.11-r0`. License `X11`. The Alpine recipe revision is `857ef3b9553dcb3927c61119359520902fd2f710`. The upstream input is pinned by its archive, `libX11-1.8.11.tar.xz`, SHA-512 `4e2191258039ad0ea7fe5d22b8b0ab5e1d101b20fa4cd0fb44c5e1ac8b2ffbb3a0ad80ac3a67a3803ca30b972476b739a0c244b2ac8b7de6a32b06dc4e2c674b`. [Source archive](https://distfiles.alpinelinux.org/distfiles/v3.22/libX11-1.8.11.tar.xz) · [Alpine recipe](https://raw.githubusercontent.com/alpinelinux/aports/857ef3b9553dcb3927c61119359520902fd2f710/main/libx11/APKBUILD) · [Complete holder notices by source file](licenses/desktop-publication/notices/libx11/source-header-notices.json).

## Private desktop runtime — libxau

The Open Group and X.Org contributors. Distribution version `1.0.12-r0`. License `MIT`. The Alpine recipe revision is `c911b00ecb8f42c3281d4be61ce9acb4fe985a14`. The upstream input is pinned by its archive, `libXau-1.0.12.tar.xz`, SHA-512 `4bbe8796f4a14340499d5f75046955905531ea2948944dfc3d6069f8b86c1710042bfc7918d459320557883e6631359d48e6173c69c62ff572314e864ff97c5e`. [Source archive](https://distfiles.alpinelinux.org/distfiles/v3.22/libXau-1.0.12.tar.xz) · [Alpine recipe](https://raw.githubusercontent.com/alpinelinux/aports/c911b00ecb8f42c3281d4be61ce9acb4fe985a14/main/libxau/APKBUILD) · [Complete holder notices by source file](licenses/desktop-publication/notices/libxau/source-header-notices.json).

## Private desktop runtime — libxcb

Bart Massey, Jamey Sharp, Josh Triplett and contributors. Distribution version `1.17.0-r0`. License `MIT`. The Alpine recipe revision is `56abd9107430e190174cbc368cf4d9faa6bdd758`. The upstream input is pinned by its archive, `libxcb-1.17.0.tar.xz`, SHA-512 `945b1f28e8b407a4d0ebf88c99ef3cbef763fd75e6eaa8e971946e44ce8dbe9b478c56ae85aaaadab7fdb25987e88570d9d4fb9ad2febd6d6bf21d644a0e10d0`. [Source archive](https://distfiles.alpinelinux.org/distfiles/v3.22/libxcb-1.17.0.tar.xz) · [Alpine recipe](https://raw.githubusercontent.com/alpinelinux/aports/56abd9107430e190174cbc368cf4d9faa6bdd758/main/libxcb/APKBUILD) · [Complete holder notices by source file](licenses/desktop-publication/notices/libxcb/source-header-notices.json).

## Private desktop runtime — libxdmcp

The Open Group and contributors. Distribution version `1.1.5-r1`. License `MIT`. The Alpine recipe revision is `614e9166706cec427fc3d907b8d981390a42e088`. The upstream input is pinned by its archive, `libXdmcp-1.1.5.tar.xz`, SHA-512 `d7a1d70a58b7d34ddd01a91d3ccbc086a36626b7081cfcbb150d24288c6adad612b042ba7ea63a218595afb2ee04384c0f8ba84ee3c6bd29913724b54e898d83`. [Source archive](https://distfiles.alpinelinux.org/distfiles/v3.22/libXdmcp-1.1.5.tar.xz) · [Alpine recipe](https://raw.githubusercontent.com/alpinelinux/aports/614e9166706cec427fc3d907b8d981390a42e088/main/libxdmcp/APKBUILD) · [Complete holder notices by source file](licenses/desktop-publication/notices/libxdmcp/source-header-notices.json).

## Private desktop runtime — libxext

The Open Group and contributors. Distribution version `1.3.6-r2`. License `MIT`. The Alpine recipe revision is `614e9166706cec427fc3d907b8d981390a42e088`. The upstream input is pinned by its archive, `libXext-1.3.6.tar.xz`, SHA-512 `fd7693b5698cc4f5e80002a2cd4bd88e5d52c755c19a0417ee73029bd65f9d77b0969e765a1febc4d8fce1ba5dfb7278717f47be742e33d8fc5eb941e769792e`. [Source archive](https://distfiles.alpinelinux.org/distfiles/v3.22/libXext-1.3.6.tar.xz) · [Alpine recipe](https://raw.githubusercontent.com/alpinelinux/aports/614e9166706cec427fc3d907b8d981390a42e088/main/libxext/APKBUILD) · [Complete holder notices by source file](licenses/desktop-publication/notices/libxext/source-header-notices.json).

## Private desktop runtime — mesa

Mesa contributors, including Brian Paul and Microsoft Corporation; file-specific copyright statements accompany the distribution. Distribution version `25.1.9-r0`. License `MIT AND SGI-B-2.0 AND BSL-1.0`. The Alpine recipe revision is `dd9d35b82a5100ea5a3440943a74ab3bf71db4e5`. The upstream input is pinned by its archive, `mesa-25.1.9.tar.xz`, SHA-512 `27d7202968f5639dda590d3647d72c6857cac74031e273edd651fc8ed7f04bda335bccd8a65a961cec368d45d6fe20d004b5375f095266459074f4bc74f5ed98`. [Source archive](https://distfiles.alpinelinux.org/distfiles/v3.22/mesa-25.1.9.tar.xz) · [Alpine recipe](https://raw.githubusercontent.com/alpinelinux/aports/dd9d35b82a5100ea5a3440943a74ab3bf71db4e5/main/mesa/APKBUILD) · [Complete holder notices by source file](licenses/desktop-publication/notices/mesa/source-header-notices.json).

## Private desktop runtime — musl

Rich Felker and the other musl contributors. Distribution version `1.2.5-r13`. License `MIT AND BSD-2-Clause AND GPL-2.0-or-later`. The Alpine recipe revision is `ddaf59b84bc6983a37d6e24d2210c2c4791642bb`. The upstream input is pinned by its archive, `musl-1.2.5.tar.gz`, SHA-512 `7bb7f7833923cd69c7a1a9b8a5f1784bfd5289663eb6061dcd43d583e45987df8a68a1be05d75cc1c88a3f5b610653d1a70f4a9cff4d8f7fd41ae73ee058c17c`. [Source archive](https://distfiles.alpinelinux.org/distfiles/v3.22/musl-1.2.5.tar.gz) · [Alpine recipe](https://raw.githubusercontent.com/alpinelinux/aports/ddaf59b84bc6983a37d6e24d2210c2c4791642bb/main/musl/APKBUILD) · [Complete holder notices by source file](licenses/desktop-publication/notices/musl/source-header-notices.json).

## Private desktop runtime — sdl2

Sam Lantinga and contributors. Distribution version `2.32.8-r0`. License `Zlib`. The Alpine recipe revision is `af8a1d285ff6a0fb2de048e17b1b66d63f17104b`. The upstream input is pinned by its archive, `SDL2-2.32.8.tar.gz`, SHA-512 `484c33638e7bd1002815bb1f6a47a292d1eaf0b963598dde65f4a3e077dfe75ee35b9ea4b3b767365b3ef4f613c4d69ce55b5e96675de562994344e83a978272`. [Source archive](https://distfiles.alpinelinux.org/distfiles/v3.22/SDL2-2.32.8.tar.gz) · [Alpine recipe](https://raw.githubusercontent.com/alpinelinux/aports/af8a1d285ff6a0fb2de048e17b1b66d63f17104b/community/sdl2/APKBUILD) · [Complete holder notices by source file](licenses/desktop-publication/notices/sdl2/source-header-notices.json).

## Private desktop runtime — zlib

Jean-loup Gailly and Mark Adler. Distribution version `1.4-r0`. License `Zlib`. The Alpine recipe revision is `a01d2885b6dc5443913a4a40f3689984ab66e7bb`. The upstream input is pinned by its archive, `zlib-1.4.tar.gz`, SHA-512 `13f02285da85956ff722d814695b96807aff7a511ebf4b6d98cf708c353920666093cc18b6653cd7992c8e75c103f7b4baf2de3a105c2db9dcd62bab2c940859`. [Source archive](https://distfiles.alpinelinux.org/distfiles/v3.22/zlib-1.4.tar.gz) · [Alpine recipe](https://raw.githubusercontent.com/alpinelinux/aports/a01d2885b6dc5443913a4a40f3689984ab66e7bb/main/zlib/APKBUILD) · [Complete holder notices by source file](licenses/desktop-publication/notices/zlib/source-header-notices.json).

See [the license index](ExternalLicenses.md) for copyright holders, exact license texts and source references.
