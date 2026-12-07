# V1.0.0 native algorithm qualification

Two short, independently shuffled comparisons measured the four changed paths. The table gives the median of seven block medians in each comparison. Each visit ran four warmups and twelve measured iterations on CPU 0 of an i5-13600K. Each iteration processed 16,384 elements, keys, or queries, with seed 173. The harness checked every iteration's count and checksum. The C, C++ and Rust binaries match the prior investigation by SHA-256. These diagnostics are separate from the user's release benchmark record. [Raw timings, hashes and audits](../tests/release/v1-native-algorithms-validation.json.gz) · [Prior source and machine-code investigation](V1-NATIVE-GAPS.md)

| Operation | Previous Clyth, ns | Qualified Clyth, ns | Native control, ns |
|---|---:|---:|---|
| Scalar Map replacement, per key | 4.997 / 4.977 | 4.697 / 4.706 | C++ 2.013 / 2.019, C 3.989 / 3.963 |
| General counted search, per query | 13.197 / 13.200 | 10.286 / 10.288 | C++ 9.539 / 9.563 |
| Fixed-needle search, per query | 6.693 / 6.666 | 1.569 / 1.569 | C 0.558 / 0.557 |
| Signed integer sort, per element | 56.787 / 56.819 | 7.227 / 7.224 | C++ 28.433 / 28.471, Rust 6.719 / 6.665 |

**Map.** For a potentially replacing put, plain scalar keys can compare the occupied home key directly. Displaced entries, strings and user equality retain the hash-fragment check. Growth and error propagation still apply on a miss. The retained hash and CC probing explain part of the remaining gap on this dense key distribution. C++ had zero displacements here while the Clyth layout required 4,107 additional visits. [Bucket source](../stdlib/collections/buckets.clyth) · [Measured bucket populations](V1-NATIVE-GAPS.md)

**Strings.** Kite derives one legal interval from the counted lengths and starting offset. A short interval compares candidates directly. Larger intervals compare the first and last needle bytes at 32 candidate starts, then verify survivors in increasing order. The last group is overlapped and masked to stay in bounds. This also handles embedded NUL. The optimized fixed-needle loop contains an unaligned 16-bit load and a comparison with the literal. It still reads the selected receiver's counted length and retains a short loop. Native C specializes both input extents on this case. The portable LLVM lane comparisons lower to YMM byte comparisons on an AVX2 target. The reported measurements use the default SDK target. [Standard library](../stdlib/strings.clyth) · [LLVM lowering](../compiler/selfhost/llvm.clyth) · [Boundary tests](../tests/conformance/string-window.clyth)

**Sort.** Arrays and Vectors of signed 32-bit integers use stable LSD radix sorting, with insertion sort for up to 24 elements, an early exit for sorted input and no passes on invariant bytes. It needs one element buffer and 256 offsets. The permutation in this benchmark varies only its low two bytes. The same timing cannot be extrapolated to full-width random keys or managed records. For general comparators, a stable indirect mergesort compares original elements and publishes the resulting permutation once. Comparator errors and staging allocation failures leave the input in its previous order. Managed-record publication requires the owning container binding. [Implementation](../stdlib/collections/sort.clyth) · [Public examples](../stdlib/README.md) · [Exception and rollback fixture](../tests/conformance/native-sort-exception.clyth)

The algorithm choice separated fixed-width keys from arbitrary comparison policies. Introsort and ipnsort are relevant unstable comparison-sort controls. Glidesort, driftsort and quadsort offer adaptivity and stable merging, with more complex run or merge machinery than the indirect sort selected here. A SIMD sorting network would need additional target and width specializations. The new implementations use independently written radix and merge algorithms. The published comparison measures only the implementations named in the table. [Glidesort](https://github.com/orlp/glidesort) · [Rust slice sorting](https://doc.rust-lang.org/std/primitive.slice.html) · [Quadsort](https://github.com/scandum/quadsort) · [Implementation provenance](../THIRD_PARTY_PROVENANCE.md)

**Compiler contribution on identical source.** Kite distinguishes the backing pointer and length of a dense container from accesses to its payload. This permits LLVM to retain the length across element stores. Unknown calls and operations that can change the descriptor still invalidate the fact. On the previous heapsort source, a diagnostic counted execution of optimized LLVM branches to the bounds-error block and verified every sorted element. At 1,024 elements, checks fell from 37,383 to 27,015 with 17,325 comparisons in both builds. At 16,384 they fell from 860,255 to 628,745 with 408,236 comparisons in both. These are executed IR predicates. The timings in the table include the algorithm change as well. [Original workload](../tests/release/v1-native-algorithms-previous-workload.clyth.gz) · [Kite dense storage](../compiler/selfhost/places.clyth)

**Qualification.** The source-only bootstrap used 461 input files. Stage 2 and Stage 3 produced identical LLVM and executable bytes. Each generation ran 140 native fixtures and passed 51 rejection checks. The sort audit injected failures at all 12 observed descriptor allocation ordinals and recorded zero live allocations on each exit. Another 521 audited executions covered 20 language and cleanup paths. The frozen Clyth HTTP/2 server built and passed its wire tests, including eviction, flow control, reset and shutdown. There is no new HTTP throughput measurement. The release retains musl and the previously qualified mimalloc 3.7.1 object. [Sealed build](../tests/release/v1-native-algorithms-source-only.json) · [SDK selection and hashes](../tests/release/v1-native-algorithms.json)

From the checkout root, use:

~~~sh
./build_bootstrapped_binary.sh
python3 -B scripts/verify-release.py --development
dist/clythc --print-identity
./benchmark.sh run --id v1-native-algorithms
~~~

The last command starts a fresh campaign under the existing 20-minute cap. To compile with the recovery SDK, invoke the executable under `dist/releases/` named by the `previous` field of the qualification receipt. The previous workload source is archived with that receipt. [Runner and resumption](CAMPAIGNS.md)
