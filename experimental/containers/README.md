# Experimental native container providers

The [full SDK comparison](../../benchmarks/results/experimental-providers/SDK-COMPARISON.md) includes every available native and Clyth collection timing, allocations, measured compiler self-builds, HTTP/2 latency and two mixed string/table applications. It compares the six private SDKs, two combination SDKs and qualified production.

These private SDKs build from the qualified public compiler. Select the Map and Set provider when building the SDK. Application declarations stay the same. The published compiler and its CC provider remain the release baseline.

## Implementation and attribution

| Component | Upstream contribution | Clyth implementation and adaptation |
|---|---|---|
| STC Map and Set | Robin Hood probing, packed fragment/distance metadata, backward-shift erase | Reuses Clyth's payload layout and copy contracts. Recovers the actual displacement when the packed distance saturates. |
| M*LIB DICT | Quadratic probing, hash/index directory, dense entry pool and free rows | Builds replacement storage before publishing ownership so allocation failure leaves the original table usable. |
| M*LIB DICT_OA | Open addressing with empty and deleted states | Uses a separate byte of state per slot to admit the complete key domain. The upstream integer control reserves two keys. Timing inputs lie in the common domain. |
| Vector | STC and M*LIB capacity growth policies | The tested alternatives replace the contiguous array's growth rule. Element operations and managed-element backing still come from the existing Clyth implementation. |
| STC string | LP64 three-word layout, 22 inline bytes, long capacity encoding, growth, counted text operations, counted views and terminated suffixes | The experimental record owns its storage. Views hold an owner borrow and offsets, reacquire bytes after relocation and check the trailing zero when a terminated range is needed. UTF-8 validation covers the complete byte extent, including embedded zero. |
| Kite | The short-string threshold in the private lexical-buffer helper was informed by STC. The existing contiguous-vector splice lowering draws on CC. | The alias correction, trusted byte access, lexical storage selection and checks for reallocation authority are independently implemented compiler work. |

The STC experiment has two distinct string paths. The native 24-byte record exercises the full experimental representation using `StcString`, `StcView` and `StcZView`. The private compiler also runs unchanged public `string` programs. It uses a local counted buffer for eligible independent copies and keeps the current ABI across escaping and foreign boundaries. Transparent SSO for every public field, container element and module ABI remains open. All layout measurements here are for little-endian x86-64.

[ExternalLicenses.json](../../ExternalLicenses.json) records the pins, original notices, derived files and independently authored compiler portions. Private SDKs and their CLI-built executables and modules carry deterministic notice bundles. Native controls compile the actual pinned C headers. Source-level attribution also covers the UTF-8 decoder and Unicode data vendored with STC.

## LLVM alias regression

Constructing a two-byte string writes its inline length through a byte pointer. Reading that length subsequently loads the overlapping 64-bit word. Giving the byte store a disjoint type-based alias tag allowed LLVM at `-O2` to fold the observed length to zero. The corrected lowering emits an untagged byte access for the overlapping storage. The failing control and fixed program differ only in the two byte-store annotations. The failing main lowers to an immediate return of −2. The corrected main returns zero. The reduced Clyth program, both optimized LLVM bodies and native instructions are preserved. [Fixture](tests/inline-alias.clyth) · [Lowering](compiler/inline_words.clyth) · [Code-generation evidence](../../benchmarks/results/experimental-providers/alias-codegen.json)

## Results

The release-mode measurements use interleaved complete blocks, CPU 0 for the recorded scalar/string matrix and CPU 2 for managed records and Vector, pinned Zig 0.16.0 and musl. Native controls compile with assertions disabled. Checksums and operation counts must agree within a workload. Instrumented allocations and hardware counters are measured separately.

| Counted-string workload, median ns/op | Production Clyth | Explicit Clyth STC port | Private compiler, public string | Native STC |
|---|---:|---:|---:|---:|
| Independent copy and indexed mutation | 14.87 | 12.27 | 3.91 | 4.96 |
| Independent copy and concatenation | 30.53 | 21.98 | 8.30 | 10.87 |
| Counted substring search | 3.29 | 3.16 | 2.91 | 3.20 |
| Owning slice | 11.27 | 10.96 | 11.16 | 4.69 |

Across the copy workload, production allocated 196,608 times. The explicit port, private public-string path and native STC each allocated 16,384 times. The corpus includes compiler and H2O identifiers, every length from 0 to 23, longer inputs and embedded zeros. Twelve measured repetitions per lane followed a warmup. [Timings and corpus](../../benchmarks/results/experimental-providers/9f1de4ae838879f9.json) · [Allocations](../../benchmarks/results/experimental-providers/allocations.json) · [Hardware events](../../benchmarks/results/experimental-providers/pmu.json)

M*LIB DICT improved managed Set insertion at 262,144 keys from 34.52 to 28.90 ns/op in Clyth. Native DICT Set insertion measured 28.58 ns/op. The separate managed Map insertion phase improved from 63.88 to 46.74 ns/op in Clyth. At 65,536 scalar keys the OA port improved insertion from 30.10 to 26.77 ns/op, but erase rose from 4.94 to 17.53 ns/op. The 262,144-element Vector append medians were 0.85 ns/op for production, 0.89 for STC growth and 0.86 for M*LIB growth. These results support keeping the qualified default. A type-only selection rule cannot distinguish insert-heavy from erase-heavy workloads on the same types. Seven warm-cache CLI builds of the scalar test produced median times of 167 ms for CC, 150 ms for STC, 146 ms for DICT and 138 ms for OA. The corresponding stripped ELF sizes were 35,704, 33,912, 34,152 and 33,704 bytes. [Managed records, growth and RSS](../../benchmarks/results/experimental-providers/managed-vector.json) · [Build costs](../../benchmarks/results/experimental-providers/build-cost.json)

| Frozen inline plaintext HTTP/2 server | Median req/s | Median run p99, µs | Server CPU ns/request |
|---|---:|---:|---:|
| Production Clyth CC | 430,953 | 36.58 | 522 |
| Clyth STC | 429,118 | 36.84 | 540 |
| Clyth M*LIB DICT | 421,993 | 37.62 | 589 |
| Clyth M*LIB OA | 423,347 | 37.34 | 584 |
| Native C H2O | 430,175 | 36.70 | 546 |

Each timed server passed the wire checks. The diagnostic run observed bucket lookups, placements and removals scaling with requests. It observed zero calls to the experimental string constructor and zero uses of the private inline-copy helper on this workload. The string SDK therefore has correctness and allocation results for H2O, with no throughput attributed to it. The server and client occupied CPUs 2 and 6. Each of nine interleaved trials used 65,536 measured requests after 4,096 warmup requests. The compiler application comparison measures frontend LLVM emission on real canonical source. The historical JSON module and benchmark inputs did not build through the current CLIs. Their diagnostics are recorded and JSON speedup remains unmeasured. [Wire results, counts and timings](../../benchmarks/results/experimental-providers/h2.json) · [Compiler and JSON application results](../../benchmarks/results/experimental-providers/applications.json)

## Reproduction

Run from the repository root on Linux with Python 3, the qualified distribution and its local native toolchain. The hardware and wire runs below use CPUs 2 and 6. Hardware counters also require host perf-event permission. The H2O wire check uses loopback. Generated SDKs and intermediates live under `.build/container-providers/`.

```sh
export PYTHONDONTWRITEBYTECODE=1
python3 experimental/containers/notices.py
python3 experimental/containers/measure.py --cpu 2 --samples 12
python3 experimental/containers/extended.py
python3 experimental/containers/validate.py
python3 experimental/containers/diagnostics.py codegen
python3 experimental/containers/diagnostics.py allocations
python3 experimental/containers/diagnostics.py pmu
python3 experimental/containers/diagnostics.py applications
python3 experimental/containers/diagnostics.py build-cost
python3 benchmarks/harness/h2_build.py --native
python3 experimental/containers/h2.py build
python3 experimental/containers/h2.py run --pairs 9
```

To reproduce the extended application comparison after the SDK and native H2O builds above, run the following commands sequentially. The wire trials use localhost. The final command regenerates the Markdown tables solely from saved receipts.

```sh
python3 experimental/containers/build.py mlib-dict --cstr
python3 experimental/containers/build.py mlib-oa --cstr
python3 experimental/containers/compare_sdks.py selfbuild
python3 experimental/containers/compare_sdks.py servers
python3 experimental/containers/compare_sdks.py wire
python3 experimental/containers/comparison_apps.py allocations
python3 experimental/containers/comparison_apps.py compiler
python3 experimental/containers/comparison_apps.py index
python3 experimental/containers/comparison_apps.py families
python3 experimental/containers/comparison_apps.py confirm
python3 experimental/containers/report_sdks.py
```

For one SDK, use `python3 experimental/containers/build.py cc --cstr` or substitute `stc`, `mlib-dict` or `mlib-oa` as the table provider. The script prints the private CLI path. The validation receipt records six byte-identical Stage 2/3 LLVM and executable pairs, ownership diagnostics, surviving views, colliding keys, full-domain keys and allocation-failure cleanup. The allocation audit covers each injected ordinal in the selected fixtures. [Validation receipt](../../benchmarks/results/experimental-providers/validation.json)
