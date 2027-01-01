# Clyth V1.0.0 collection and scalar benchmarks

The [V1.0.0 qualification report](results/V1.0.0.md) supersedes the availability and release-selection information below. This earlier campaign retains its original measurements.

Clyth tracked native CC on linked-list append and prepend and matched native C on the integer recurrence. The current release more than halves int32 Vector append time. Existing-key Map replacement and fixed-needle search still favor C.

## Seven measured languages

Median **ns/op**, lower is faster. This table records the preceding release. Each cell comes from the same 16,384-element, seed-173 run on CPU 0. Seven shuffled blocks contributed one median each after four in-process warmups and three measured iterations. Array scatter counts a read and a write as two operations. Copies and sorts report time per element. These are measured warm kernels. JVM, .NET and V8 tiering, boxing, collection layout, allocator behavior and algorithm choice affect their numbers. Node used BigInt for the integer recurrence. The [original run](results/history/v1/2026-11-28-a987c0e95e9a1be3c6a02bd6e43e0da4ff9ac5e15e3c3a95094bcce3a40ca0a7.json) also gives 1,024-element results, cold samples and uncertainty.

| Operation | Clyth (ns/op) | C (ns/op) | C++ (ns/op) | Go (ns/op) | Java (ns/op) | C# (ns/op) | Node (ns/op) |
|---|---:|---:|---:|---:|---:|---:|---:|
| array.scatter | 0.50 | 0.48 | 0.50 | 0.57 | 11.73 | 1.03 | 6.21 |
| array.sort | 56.27 | 64.05 | 28.59 | 36.70 | 124.35 | 101.92 | 29.52 |
| vector.growth | 2.50 | 1.88 | 0.32 | 1.03 | 7.64 | 2.77 | 17.49 |
| list.append | 7.67 | 7.71 | 7.47 | 22.61 | 8.92 | 20.96 | 5.06 |
| list.prepend | 7.52 | 7.52 | 7.86 | 24.48 | 8.93 | 22.24 | 3.07 |
| list.known_node_edit | — | 6.62 | 2.18 | 11.30 | 8.07 | 11.67 | 1.93 |
| map.replace | 4.81 | 4.23 | 2.03 | 5.13 | 15.24 | 3.66 | 13.11 |
| map.collision_insert | 119.61 | 76.80 | 29.26 | — | 233.48 | 144.12 | — |
| set.miss | 3.36 | 6.08 | 3.47 | 5.62 | 8.38 | 14.67 | 16.18 |
| string.find | 7.41 | 0.55 | 3.92 | 3.82 | 21.30 | 11.27 | 8.34 |
| scalar.recurrence | 3.22 | 3.22 | 2.74 | 3.24 | 11.81 | 2.85 | 12.87 |
| scalar.float_recurrence | — | 1.37 | 2.35 | 1.37 | 12.98 | 2.35 | 15.40 |

Set misses were particularly fast in Clyth on these disjoint integer queries. Under forced collisions the Clyth Map was slower than CC. Both use 16 distinct keys per hash in that test. Clyth uses a user-defined Copyable key, while CC stores a C record. Sorting uses heapsort in Clyth, qsort in musl C and library-specific algorithms elsewhere. Node's linked-list control uses explicit JS nodes. Rust source is available but rustc was absent. A dash denotes an unavailable contract in a measured language. Clyth lacks a public stable node cursor and binary64 arithmetic in this release. Go and Node lack a custom-hash hook for their built-in map.

## Production Vector change

Median ns per append, one core, empty vector, full sequence checked after timing. Each campaign used 24 interleaved blocks covering all four-program execution orders. Timings exclude four warmups and use the median of seven subsequent iterations per block. C uses the pinned CC append macro. C++ uses `std::vector<int>::push_back`. Both controls keep their normal release optimizer.

| Applications and seed | Elements | Previous Clyth (ns/append) | New Clyth (ns/append) | C (ns/append) | C++ (ns/append) |
|---|---:|---:|---:|---:|---:|
| Original snapshot, 173 | 1,024 | 2.261 | 0.835 | 1.792 | 0.404 |
| Original snapshot, 173 | 16,384 | 2.469 | 1.147 | 1.915 | 0.319 |
| Expanded suite, 541 | 16,384 | 2.451 | 1.141 | 1.916 | 0.525 |
| Expanded suite, 911 | 16,384 | 2.448 | 1.134 | 1.911 | 0.526 |

On the original 16,384-element workload the paired new/previous ratio was 0.462 (95% median interval 0.446–0.468). C++ retained a substantial lead. Changing the surrounding benchmark application changed the optimized C++ timing even though the append loop stayed identical. The original control's executable text, data and read-only data match the earlier C control; the original C++ executable hash also matches.

**What changed in Kite.** Previously the emitted capacity test already kept `v_push` and `clyth_failed` on the full-capacity edge. The cold call received the address of the entire descriptor. The x86-64 loop consequently reloaded size, capacity and backing, and wrote size back to the stack. Kite now emits a typed append whose cold helper receives the old backing, capacity and width. It returns new backing and capacity together. Only successful allocation commits the replacement. In optimized LLVM the descriptor fields travel around the loop as SSA values. In assembly the common path compares registers, stores the element and increments a register. The capacity branch stays. The change adds no up-front reservation, copy, ownership check or element bounds check. Existing exact-trip append optimization still applies when its separate capacity proof succeeds. [Raw LLVM and assembly excerpts, hashes and interleaved samples](results/raw/evidence/95d359c9d89905002bdec51b810908dda488b87bd9fc36f0a34df66afb4078cc.json)

## Workload boundaries and remaining gaps

Warm medians on the expanded applications, 16,384 elements or queries, seed 173, 12 shuffled blocks. Ratios across these operations have different meanings. Copy timings are per element. Search timings are per query.

| Operation | Clyth (ns/op) | C (ns/op) | C++ (ns/op) | What the clock includes |
|---|---:|---:|---:|---|
| Independent array copy | 1.010 | 1.020 | 0.512 | Acquire independent destination, copy, mutate, check every destination element and release. Check source afterward. |
| Preallocated array copy | 0.066 | 0.071 | 0.068 | Copy into an existing destination. Independently verify source and destination after timing. |
| Fixed string search | 10.194 | 0.558 | 3.823 | Two known four-byte inputs, constant two-byte needle containing NUL. C can specialize three comparisons. |
| Counted string search | 13.477 | 97.723 | 9.526 | Runtime byte inputs with NUL, alternating hit/miss needles and varying starting offset. Musl C uses `memmem`, C++ uses `std::string::find`, and Clyth uses `find_from`. |
| Scalar Map replacement | 4.996 | 3.951 | 2.001 | Replace present keys in a prefilled table. Actual native hash policies and layouts apply. |

The old `array.copy` series mixed acquisition and preallocated copying. Its raw observations remain in historical runs. Adjusted-C diagnostics that inhibited inlining are archived separately from the benchmark controls. The new search measurements illustrate the effects of specialization, algorithm and libc on this particular corpus. The fixed search still reaches Clyth's counted-search tail. Map replacement still calls the specialized bucket-placement routine. Neither timed path performs a Vector append. In a separate paired replay of the original executable workload, old/new Clyth took 7.45/8.92 ns per fixed search and 4.74/4.86 ns per replacement. The expanded executable also showed slowdowns, 9.70/10.16 and 4.72/4.98 respectively. The specific machine-level cause of those secondary regressions is unresolved. [Workload checksums, samples and statistics](results/history/v1/2026-11-28-7acd89d1fc68938198e55c7e75320f7620eca0efa4ec5696925a8a18ee2d3e8b.json)

**Managed Map and matched search.** The native controls also now permit ordinary allocation elision in managed get-and-copy, and full inlining in the supplemental counted-search algorithm. At 262,144 keys, Clyth and inline CC measured 61.02 and 60.37 ns/insertion; get-and-copy measured 52.17 and 53.30. The independent-copy observable checks remain. Prior native copy-materialization barriers and forced function boundaries are identified in the historical evidence. On the longer matched search algorithm Clyth measured 1.61 ns/query and C measured 2.00. Each result describes its own search corpus. [Matched native measurements](results/history/v1/2026-11-28-e278129416f919db0847eacd9a039984c0353f2e301497c1002ac7d453f0c02c.json)

**JIT timings.** A dedicated 16,384-element sort run measured process launch, configuration parsing and exit with zero iterations. Medians were 18.57 ms for Java, 19.53 ms for .NET and 60.93 ms for Node. Following 32 warmups, four successive 32-iteration windows met the declared timing-plateau test in all six .NET and Node processes and in zero of six Java processes. These results establish timing stability only for the cases that passed. JIT compilation tier was unmeasured. [Startup, warm and plateau results](results/history/v1/2026-11-28-7782a1791609da5e147577d4c7995740b7a2e0abc2fc01801be8d40ebedd009a.json)

**HTTP/2 regression check.** Across 24 interleaved blocks of 65,536 verified responses, the new release measured 426,994 req/s, the previous Clyth release 428,430 and native inline C 426,845. Corresponding p99s were 37.40, 37.22 and 37.37 µs. Server CPU through shutdown was 525, 519 and 547 ns/request respectively. Both allocation-instrumented candidate runs exited with zero live allocations. [HTTP samples and release identities](results/history/v1/2026-11-28-0d592429ecc8d8c1e898dd72dca1bc53f942a8d0b9a7f1b87d69b64bc5b86540.json)

Reproduce the append comparison using two pinned public CLIs and a fresh output directory.

~~~sh
previous=dist/releases/clyth-v1.0.0-c084ebd503a362cb2e69f2cd240a2c6030a1727527d3addb58b41c36325e51d4/bin/clythc
python3 -B benchmarks/harness/matched/compare_append.py "$previous" dist/clythc .build/append-confirm --blocks 24 --seed 541 --cpu 0
mkdir -p .build/original-controls
tar -xzf historical/benchmarks/operation-boundaries.tar.gz -C .build/original-controls
python3 -B benchmarks/harness/matched/compare_append.py "$previous" dist/clythc .build/append-original --sources .build/original-controls/benchmarks --blocks 24 --seed 173 --cpu 0
~~~
