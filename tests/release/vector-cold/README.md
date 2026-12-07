# First-use Vector growth on Linux

The r6 Vector append loop still benefits from the qualified lowering. Its slow first traversal on the benchmark host comes predominantly from faulting in a 2 MiB anonymous transparent huge page when mimalloc first services a 16 KiB reallocation. Keep the existing allocator configuration. Two configurations that improve this particular first traversal regress other measured workloads.

## Measurements

Each value is elapsed nanoseconds per push for 16,384 unreserved integer pushes. Cold means the first kernel in a fresh process. Program startup, collection construction, input generation outside the append loop, post-timer element verification, and destruction have their own boundaries. The source computes the same key sequence and verifies every element in all three languages. The process's heap and machine caches need not be cold when the timer begins.

| Implementation | Original r6 cold | Original r6 warmed | Targeted cold | Targeted warmed |
|---|---:|---:|---:|---:|
| Clyth, musl and mimalloc 3.7.1 | 5.779 | 0.179 | 3.320 | 0.178 |
| C++ standard vector | 1.967 | 0.524 | 1.748 | 0.526 |
| Rust Vec | 1.001 | 0.469 | 0.986 | 0.469 |

The original immutable run has six cold observations and 192 measured iterations per language. Its raw ID is `45726fe7d1565d47e9d51b07e6cf7dbaa210781b9543e8a6b84e7689b15cc9d9`. The targeted comparison used the same three binaries, 61 interleaved fresh processes per implementation, logical CPU 0, seed 173 and 36 iterations per process. Targeted warm results are medians of per-process medians for iterations 5–36. All outputs passed element-count and checksum validation. The host was a Core i5-13600K running Nobara 44 with Linux 7.3.7, 4 KiB base pages and THP set to `always`. The targeted measurements ran during development on a shared host. Absolute cold results varied between runs.

## Evidence for the cause

A separate diagnostic executable instruments allocation imports at the application object boundary. It records monotonic time, minor and major faults by allocation, and anonymous huge-page residency before and after the first kernel. The SDK still supplies the real allocator. The release executable supplies the comparative timings above.

* Two observed allocations occur before the first timer. Both the first and second append loops call realloc nine times, for 256 B through 64 KiB. The outlined growth function appears on capacity exhaustion. The generated LLVM contains the qualified dense growth path.
* Across 23 instrumented processes, the **16 KiB request alone** took a median 43.450 µs on first use and 0.162 µs on its second use. The median first kernel incurred one minor fault and zero major faults. Anonymous huge-page residency increased from 2,048 to 4,096 KiB. The same observation repeated when rebuilding the diagnostic with the instructions below.
* Two separate process-local controls removed that additional huge page. Disabling eager arena commit yielded 44 minor base-page faults and a 4.395 µs median for the 16 KiB request. Disabling transparent huge pages in mimalloc yielded 44 faults and 3.250 µs. Timing includes copying the previous allocation. Instrumentation overhead contributes to absolute durations.

## Which release introduced the difference?

Six archived SDKs compiled the same [archived collection source](../v1-native-algorithms-previous-workload.clyth.gz). It has SHA-256 `a0e93c0c084579ab6bf9322c860e3b1f4feb4f65fa46f26596b7eb3a50d94993`. Each executable ran in 31 interleaved fresh processes. The last tested pre-mimalloc SDK, `0f6b75`, measured **2.187 cold / 1.269 warmed**. The first qualified mimalloc SDK, `279e0f`, measured **3.560 / 0.178**. The current frontend compiling the archived source measured **3.431 / 0.178**.

The transition pair emitted **byte-identical application LLVM**, SHA-256 `2e9fab3910980b923e758e3189f07dcf0000ac892da863fe9164f29ed24f5a58`. The first mimalloc executable also reproduced the original [allocator link qualification](../allocator-link.json) byte for byte. This places the observed change at allocator selection. The earlier allocator's warmed growth was substantially slower.

## Configuration checks

* Disabling eager commit improved 16K cold growth to **1.922 ns/push** while keeping its warmed median at 0.179. In nine interleaved checks it increased 1,048,576-element cold growth time by a median **97.3%** (paired), and warmed 262,144-element Set miss time by **9.6%**. Both regressions appeared in all nine pairs.
* Building mimalloc with 32 KiB arena slices (`MI_ARENA_SLICE_SHIFT=15`, default 16) also avoided the extra huge page at this size. It measured **0.323 ns/push** cold and 0.189 warmed. The warmed regression reproduced in every pair of two separate comparisons (43 and 67 pairs). The median paired increase was **6.1%** and **5.9%**, respectively. Whole-lifecycle results varied. This allocator-wide setting lacks release qualification on other workloads and page sizes.

The observed regressions rule out shipping either change under the warmed-performance requirement. These findings apply to this workload, allocator revision and host page policy.

## Reproduce the diagnosis

From the repository root on Linux x86-64, with the qualified SDK available, GNU objcopy, taskset, awk and procfs:

```sh
tests/release/vector-cold/diagnose.sh
head -n 15 .build/vector-cold-diagnostic/observed.trace
cat .build/vector-cold-diagnostic/control.rows
```

Use `CLYTHC` to select another installed SDK and `VECTOR_CPU` to select an allowed CPU. Run with the usual production allocator environment. Each control row contains elapsed ns, operations and checksum. A `grow` diagnostic row contains the zero-based sample index, requested bytes, elapsed ns, minor faults, major faults and a pointer-moved indicator. This command compiles only the existing collections program and runs the Vector growth case.

[Compressed raw diagnostic observations](observations.json.gz) include sample arrays for all comparisons, release and executable hashes, allocator settings, per-reallocation traces and full portfolio outputs. These receipts are separate from the public benchmark history.
