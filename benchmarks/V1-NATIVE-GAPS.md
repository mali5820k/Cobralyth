# Four native performance gaps in the qualified V1.0.0 compiler

The most actionable finding is in string search. Kite already knows the fixed needle is two bytes. It loses the useful facts about the **receiver and the remaining search window** before the final byte comparison. The Map and sort comparisons also expose real differences, but changing ownership lowering would miss their main causes.

## Measurements and scope

These are recovered `v1-final` measurements on the i5-13600K, CPU 0, seed 173. At each size the runner interleaved seven blocks, with eight warmups and 128 measured iterations per visit. Times are medians of block medians. The last column is the observed range of the seven *paired* block ratios at 16,384, with Clyth time in the numerator. It describes run-to-run spread. Sorting is per element, replacement per key and search per query. Search size counts queries, not bytes in the haystack. [Campaign and methodology](results/campaigns/v1-final/SUMMARY.md)

| Workload and reference | 1,024, Clyth / reference (ns) | 16,384, Clyth / reference (ns) | Paired ratio range at 16,384 |
|---|---:|---:|---:|
| Scalar Map replace / C++ | 2.875 / 1.975 | 4.993 / 2.004 | 2.45–2.52× |
| Counted search / C++ | 13.301 / 9.761 | 13.053 / 9.490 | 1.36–1.39× |
| Fixed search / C | 7.857 / 0.571 | 7.590 / 0.557 | 12.13–14.06× |
| Array sort / C++ | 21.665 / 4.166 | 56.472 / 28.163 | 2.00–2.01× |
| Array sort / Rust | 21.665 / 4.172 | 56.472 / 6.302 | 8.89–9.03× |

I verified the four timed ELF hashes against the campaign build inventory. The public Clyth compiler reproduced the **entire timed executable byte for byte**. I traced the compiler's Core decisions in source, its frontend-emitted LLVM, the optimized LLVM and the actual x86-64 binaries. A second Clyth link retained symbols for navigation. Its whole text section differs, so I checked the byte range of each cited Clyth function individually against the timed binary, including the linked byte scanner. The functions match. The two structural probes used disposable diagnostic copies and produced counts only. No new timings enter this report. [Campaign inventory and raw record index](results/campaigns/v1-final/index.json)

## 1. Scalar Map replacement

Both programs prefill a map with the same permutation of every integer from zero through N−1. They time one update of each existing key, then verify every value outside the clock. The public operations can insert on a miss. Every measured update hits. The programs have equivalent behavior and different hash policies. [Clyth workload](clyth/collections.clyth) · [C++ workload](cpp/collections.cpp) · [Raw Map samples](results/raw/fcf523e946a6d2d03e2e8809b6ad30fead7e138f21b029ba0065f96737e52f30.json.gz)

* **Clyth** specializes `Map<int32,int32>.put` to the CC-derived bucket placement routine. Optimized LLVM has two wide hash multiplies, a mask, a 16-bit home tag and fragment check, an integer key comparison and, on displacement, dependent tag reads that decode the next triangular offset. The x86 hash uses two full-width `mul` instructions at `0x10317b5` and `0x10317c4`. On a hit, publication is **one 32-bit store**. The call returns a success bit and the caller branches because the miss path can grow the map and fail. No allocator call, destructor, owner transfer or metadata publication executes on these hits. [Map API](../stdlib/collections/map.clyth) · [Bucket lookup and placement](../stdlib/collections/buckets.clyth)
* **C++** also calls an out-of-line function. GCC's `operator[]` uses the integer hash and a bucket-count division, reads the bucket's predecessor and first node, compares its key and returns the value address. The caller stores the new integer. The dense key domain gives this implementation a particularly favorable distribution.

An untimed probe stopped after the original prefill and inspected the directories. “Additional visits” counts the links beyond the first bucket across one successful lookup of every key.

| Keys | Clyth buckets | Occupied Clyth home buckets | Additional visits | Longest Clyth chain | C++ buckets | Longest C++ chain |
|---:|---:|---:|---:|---:|---:|---:|
| 1,024 | 2,048 | 803 | 257 | 4 | 1,109 | 1 |
| 16,384 | 32,768 | 12,896 | 4,107 | 5 | 20,753 | 1 |

The extra hash and probe work is established. The share of the 2.989 ns gap from those operations, cache behavior, and caller status handling is unmeasured. The native CC control is closer at 3.963 ns, but it hashes four bytes and can populate different buckets. It is not a clean subtraction for Kite overhead. [C control](c/collections.c)

**Decision:** keep the production hash and table. If a pre-release Map change is considered, the smallest candidate is a plain-key, plain-value hit path with the fragment shortcut evaluated against a direct integer-key comparison. The library already has direct home comparison for plain lookup, while placement requests the insertion form. Preserve the home-occupancy test and isolate the fallible miss path. This is low-to-medium implementation complexity with a real performance risk on misses, displaced keys and expensive equality. Scope it to certified cheap native equality. The data support no numerical prediction or change to the managed Map path.

## 2. Counted substring search

Inputs are files read before timing. At seed 173 the haystack is 268 bytes and the hit needle is seven bytes, hex `19 00 26 37 27 0c 5f`, first matching at offset 141. Half the queries use a missing needle starting with `7e`, a byte absent from the haystack. Start positions span 0–31. Both implementations return the first byte offset and accumulate the same checksum. Runtime inputs prevent either compiler from treating the needle as a source literal. [Corpus generator and oracle](harness/run.py) · [Clyth workload](clyth/collections.clyth) · [C++ workload](cpp/collections.cpp) · [Raw counted samples](results/raw/89b1703997409bb03186f9af8eef7f9c2919043713e03b8a8830d92c9b49b8ec.json.gz)

Both paths scan for the first byte and compare candidates. A hit sees first-byte candidates at 24, 36, 51 and 141, less any position before its start. A miss scans once. That yields **2.406 first-byte scans per query** averaged over the actual 32 start/needle combinations. This explains why the scan primitive matters even with a seven-byte pattern.

* Clyth borrows the local receivers in this loop. There is no per-query clone, allocation or destruction. The 16-lane matcher only accepts widths 1–4, so these queries call the general tail. Its descriptor arguments and separate `limit` lose the relation between a successful candidate and the last valid match start. A fit branch survives the optimized LLVM even though the scanner supplies an upper-bound assumption. Length-class dispatch also survives. For width seven, the final equality uses two overlapping four-byte loads **per operand**, which are valid. Several invariants are already outside the inner candidate loop. [Clyth search](../stdlib/strings.clyth) · [Kite text-window lowering](../compiler/selfhost/text_values.clyth) · [LLVM range contracts](../compiler/selfhost/llvm.clyth)
* The packaged Clyth `memchr` at `0x1037ee0` calls Zig's `mem.findScalarPos`, exchanges an optional index through the stack and converts it back to a pointer. Its long scan already uses 16-byte XMM compares and masks. C++ calls glibc `memchr` and `memcmp` directly from the inlined find loop. On this host glibc resolves `memchr` to `__memchr_avx2`, with 32-byte YMM compares. An ISA or libc difference is part of the out-of-the-box result. Equating “static musl target” with “scalar scan” would be incorrect.

**Decision:** a medium-complexity candidate is to pass a **validated counted window** into the library tail, keeping byte pointers, lengths and last legal position together. A candidate from that exact window can go directly to byte comparison. Retain the public checks for arbitrary offsets, empty patterns and independent calls to the matcher. This works with the existing libc and SIMD. The measured gap is 3.563 ns/query. Its division between the scan implementation and Kite's extra control flow is unknown. Defer wider ISA dispatch until there is an independent reason to ship and maintain it.

## 3. Fixed two-byte search

Both implementations select one of two four-byte haystacks, `ab\0x` and `ab\0y`, and search for `\0x`. The answers are 2 and −1. The C control explicitly tests the three legal starts with `memcmp(..., 2)`. The timed C executable has three immediate `cmp word ptr [...], 0x7800` instructions at offsets 0, 1 and 2 on this little-endian target. There is no call or byte-scanning loop. This is a legitimate specialized control. C++'s ordinary string API takes 3.823 ns/query on the same case, which helps put C's 0.557 ns in context. [C control](c/collections.c) · [Clyth receiver](clyth/collections.clyth) · [Raw fixed samples](results/raw/0f0327cc5a012203da867a85ae4b7e0d487ed50696b7394f1f2679427906b4a0.json.gz)

Kite lowers the indexed receiver through `kiteLoadPlace`. Its extension-method rule accepts a stable local binding but falls back to `cloneText` for this projected element. The optimized loop therefore loads a descriptor, calls `text.clone`, tests failure, reads its count, enters the general tail and tests the cleanup tag afterward. **Neither literal allocates or frees in this loop.** The array contains aligned static descriptors and the clone returns the input pointer. A mutable heap-backed receiver could take a different branch. The width-two literal already specializes the long SIMD path, but a four-byte haystack can never enter it. The out-of-line short tail still uses the general search interface. [Place and observer rules](../compiler/selfhost/places.clyth) · [Clone and cleanup](../compiler/selfhost/text_values.clyth) · [Search tail](../stdlib/strings.clyth)

**Decision:** this is the clearest bounded pre-release candidate. First, carry a proven small needle width into the short tail. A few valid starts can use direct unaligned byte/word comparisons with first-match order preserved. An inexpensive runtime extent check can establish the window even when Kite cannot prove the indexed strings have the same length. Second, allow projected receivers to borrow when the selected method and subsequent argument evaluation cannot invalidate, mutate or retain the backing. The small-window change is relatively low risk. The borrow extension is medium risk and must reject a callback or argument that can replace the element before the read. Keep independent snapshots where observable. Required gates include embedded NUL, empty/short inputs, final legal position, no over-read and alias invalidation. The observed 7.033 ns/query difference applies to this tiny shape only.

## 4. Native array sort

All three implementations prepare the same dense signed-32-bit permutation before timing, sort ascending, and verify **every element** after timing. They use different implementations of the requested operation. Clyth's benchmark defines its own in-place binary heapsort. C++ uses libstdc++ `std::sort`, with a direct call to `__introsort_loop` and a finishing insertion pass. Rust calls the concrete `ipnsort::<i32>`, with specialized partition and small-sort code. C++ and Rust also instantiate the two array sizes as compile-time constants. The test covers a deterministic modular stride and unique keys. It does not characterize duplicates, sorted input or arbitrary distributions. [Archived Clyth heapsort workload](../tests/release/v1-native-algorithms-previous-workload.clyth.gz) · [C++ sort](cpp/collections.cpp) · [Rust sort](rust/collections.rs) · [Raw sort samples](results/raw/59ccd66c1bedb4a7cf746df3604a58a23c56cbf5347c7064b6c28f55a707b7f8.json.gz)

Kite/LLVM already inline `sift` and compare integers directly. There is no indirect comparator, array copy or allocation in the sorter. Heap descent follows data-dependent child positions. In the timed x86 binary, `0x102d4c4` loads the descriptor length, two `jae` branches check the children, and the length is checked again at `0x102d543` after writing the first swapped element. The independently passed `end` and the actual allocation length are distinct facts. Their relationship and the separation of array data from its descriptor have not survived sufficiently to eliminate those checks. [Kite range analysis](../compiler/selfhost/loop_ranges.clyth) · [Checked indexed places](../compiler/selfhost/places.clyth)

An untimed diagnostic counted evaluations of the optimized LLVM branches targeting the bounds-error block and the integer element comparisons. It verified the complete sorted result at each size. A combined bounds predicate counts once. These are dynamic **IR predicate counts**, not retired branch counts or cycle estimates.

| Elements | Element comparisons | Evaluated IR bounds predicates | Bounds predicates per element |
|---:|---:|---:|---:|
| 1,024 | 17,325 | 37,383 | 36.51 |
| 16,384 | 408,236 | 860,255 | 52.51 |

**Decision:** the largest library opportunity is a production sort for native contiguous arrays with a specialized integer comparator and a vetted partition-based implementation. Keep heapsort independently identifiable in the historical comparison. The narrower Kite opportunity is an extent-checked native span whose length remains valid across element stores. Heap-child arithmetic also needs a non-overflow proof. Changing when an invalid caller observes a bounds failure or partial mutation would change semantics. Neither a universal bounds-elision pass nor a new sort implementation is a straightforward release patch. Compare identical algorithms before assigning any fraction of the 28.309 ns/element C++ gap or 50.170 ns/element Rust gap to Kite.

## Evidence identity

| Item | SHA-256 |
|---|---|
| Qualified SDK identity suffix | `72561301e69937bc3f069f31b2ff8aba7230f332f9ac5b8f1053539d2423710c` |
| Clyth timed ELF and public rebuild | `a070f65621d6d9fa33cae1049cfe565390aedb4c4ef9625bfe0e1f2adb9257c5` |
| C timed ELF, Zig 0.16.0 | `54ade5df92c0b570eda45ab9107d8e0238d4959af87e19a70d0b0e429c22f567` |
| C++ timed ELF, GCC 16.2.1 | `6334561ba506c91b7b4995fd9b32faba0159d2c7cc074cfc212112f2b7cc6ec7` |
| Rust timed ELF, rustc 1.99.1 | `5e78d25c102d89e6ea2ead63d17d65225a9f138895c639549e8ef856e031ddda` |
| Frontend-emitted benchmark LLVM | `d27f24956781413d5b741fd5c5dd9caf79595d7275dbfeaa3029577846157852` |
| Optimized benchmark LLVM | `7765ea9b98f4e3f45d2f437e57d4635f2f50489007bd0ddfc4a3b76d6b2a157c` |

To inspect the original binaries locally, the campaign stores them under `.build/bench-platform/apps/{clyth,c,cpp,rust}/app`. The diagnostic LLVM, assembly, disassemblies and structural probes from this investigation are under `.build/v1-gap-analysis/`. The preserved raw samples and source links above remain usable independently of that disposable directory.
