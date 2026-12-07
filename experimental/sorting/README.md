# Native sorting comparison

These are private, separately buildable sort implementations. They exercise the public release compiler with optimized native controls on identical little-endian inputs and a separately constructed sorted oracle. They do not call a foreign sort from Clyth.

| Lane | Contract and algorithm | Scratch and worst case |
|---|---|---|
| glidesort / kite-glide | Stable, run-adaptive partition/merge hybrid. Clyth adapts the full-scratch mode. | Linear scratch in these tests, O(n log n) comparisons. |
| driftsort / kite-drift | Stable, Powersort scheduling and deferred stable quicksort. | Adaptive scratch. Balanced fallback bounds comparisons by O(n log n). |
| ipnsort / kite-ipn | Unstable, sampled quicksort, equal-pivot partition, heap fallback. | Logarithmically bounded recursion, no sort heap for primitive keys. O(n log n) worst case. |
| quadsort | Stable C control, quad merges and rotation fallback. | Upstream normally requests linear scratch and can rotate when allocation fails. Quadsort's published comparison bound is O(n log n). |
| introsort | Unstable GNU libstdc++ introsort. | O(log n) stack, O(n log n) worst-case comparisons. |
| radix | Qualified Clyth signed 32-bit LSD radix with invariant byte elimination; small arrays use insertion sort. | Normally one n-word buffer and 256 counters. O(n) for fixed-width keys. |
| adaptive-i32 | Clyth integer candidate using monotonicity, bounded counting, rebased two-byte or full-width radix. | Dense range uses one bounded histogram. All scratch allocations precede input modification. |
| kite-stable | Qualified stable Clyth indirect bottom-up merge plus permutation publication. | Linear scratch, O(n log n) comparisons. |
| natural | Original stable Clyth natural runs with a binary-carry merge schedule, short stable insertion and private indices. | O(n log r) comparisons for r runs including the linear scan; up to linear scratch. |
| ordinal-ipn | Clyth ipnsort on private indices with a total order over user key and original position. One strict user comparison breaks each tie in input order. | O(n log n) comparisons. Costs of allocating and publishing private order still apply. Equal-heavy inputs lose the duplicate-key partition advantage. |

## Method

Both sizes (1,024 and 16,384) use full signed-range random keys, random signed 16-bit keys, eight distinct values, ascending, descending, ordered 128-element runs, an organ pipe and a 97-key sawtooth. The two deterministic seeds are 173 and 541. The scalar oracle checks every result. Records have two intact 64-bit payload fields, a key and an identity. The validator checks the permutation, payload and original equal-key order for stable implementations. Counted byte strings include embedded NUL, a common prefix and variable lengths. Equal byte strings are indistinguishable through ordinary Clyth string value semantics. The record fixture independently checks stable identity.

Each visit restores the same data outside the timed interval and verifies it afterward. All algorithm allocations, comparisons, publication and scratch destruction are within the interval. Native controls move direct record values or string descriptors. Clyth preserves object identity and publishes private permutations after all fallible comparisons. The secondary Rust handle control applies the same logical private-order discipline and accounts for publication. Native controls use system allocation, Clyth its qualified musl/mimalloc runtime. The CPU, versions, compiler and binary identities, input hashes, block counts and every elapsed time are in the manifest and raw receipts. Clyth uses the SDK's default release flags, the C/C++/Rust upstream controls use -O2 or opt-level=2. These tests do not extrapolate from one system or claim equivalence of every comparator and storage layout.

The independent meter runs outside clean timing and records heap allocation calls and maximum simultaneously live requested bytes after excluding input setup. It verifies zero outstanding measured bytes. Scope excludes allocator retention, stack and RSS. The ownership harness keeps a live view to a NativeCell-bearing record, injects comparator exceptions and each allocation/reallocation failure ordinal, checks original order on rollback, verifies exactly-once resource destruction, and compiles a stale-view negative fixture.

## Reproduction

Use the rustc/libstdc++ revisions identified in the measurement manifest. Previous SDK releases remain directly selectable by setting `SORT_CLYTHC` to their absolute `bin/clythc` path. The default for this study is the original qualified SDK. Both upstream checkouts must be pristine. The following commands run only sorting.

```bash
mkdir -p .build/sort-study
git clone https://github.com/orlp/glidesort .build/sort-study/glidesort
git -C .build/sort-study/glidesort checkout a9bac7f27179d7d2d97ab6fdebbd42dd6477de3d
git clone https://github.com/scandum/quadsort .build/sort-study/quadsort
git -C .build/sort-study/quadsort checkout 4c357224cd9b53382248affc64e295726697bd35
experimental/sorting/build.sh
experimental/sorting/build-ports.sh
python3 -B experimental/sorting/measure.py .build/sort-study/run-173 --ports --seed 173
python3 -B experimental/sorting/measure.py .build/sort-study/run-541 --ports --seed 541
python3 -B experimental/sorting/audit.py
python3 -B experimental/sorting/check_ownership.py
python3 -B experimental/sorting/handles.py
python3 -B experimental/sorting/report.py .build/sort-study/run-173 .build/sort-study/run-541 --out .build/sort-study/published
```

[Implementation provenance and exact port boundaries](PROVENANCE.md) · [Final comparison and raw data](../../benchmarks/results/experiments/sorting-2026-11-28/README.md)
