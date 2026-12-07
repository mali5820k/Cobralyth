# Counted byte kernels on the Clyth SDK

This experiment builds the original StringZilla 5.3.2 serial and Haswell CPU kernels and compares them with musl and independently compiled Clyth LLVM under the same static Zig/musl release settings. The selected implementations emit target-independent LLVM. StringZilla's native headers and its Haswell instructions are confined to the comparison executable. [Pinned source](https://github.com/ashvardanian/StringZilla/tree/3cd0f9bcab97912dd36ca4ca4253f1f46b33ef8e) · [Upstream citation and license](licenses/)

| Operation | Selection in the integrated candidate |
|---|---|
| Single-byte search | Keep musl's bounded `memchr`. The portable 32-byte mask/first-set-bit experiment helped 63-byte scans and regressed long scans on this portable x86-64 build. |
| Substring | Retain Clyth's counted endpoint search and add an optional third comparison when both endpoints equal each other and the middle byte differs. A positive filter result still requires complete counted equality. This adapts Ash Vardanian's three-byte search filter. |
| Long equality | Adapt StringZilla's early-out 32-byte blocks to portable LLVM, including a final entirely in-bounds window. Preserve existing small-count loads. |
| Ordered comparison | The upstream serial word comparator was fast. The public path has no separate stdlib-wide `memcmp` override. Clyth's user-supplied ordering can throw or implement arbitrary semantics. The comparison alone does not authorize replacing it. |
| Copy | Retain ordinary LLVM memcpy and overlapping memmove semantics. Short and medium dynamically sized copies were competitive. Upstream AVX2 improved the 4 KiB copy on this host. These results do not justify replacing specialized constant-size copies or changing alias contracts. |
| Initialization | Use a vector body with overlapped in-range head/tail stores for qualifying dynamic native-span and numeric-directory fills. Existing fixed-size initializations remain available to LLVM for scalar replacement and memset optimization. |

## Reproduction

```bash
git clone --depth 1 --branch v5.3.2 https://github.com/ashvardanian/StringZilla.git .build/final-fundamentals/StringZilla
python3 -B experimental/byte-kernels/study.py prepare --sdk dist/releases/clyth-v1.0.0-57ee75718de667ac792f4d2b010745b15d1a0909f36c6c7dc4cac5faa93a433e/bin/clythc
python3 -B experimental/byte-kernels/study.py measure --out .build/final-fundamentals/bytes/reproduction
```

The archived input contains the exact counted-search and equality definitions emitted before this change. Only the benchmark entrypoints expose validated raw spans, allowing calls with identical data layout. The driver compares first and last accessible addresses of protected pages, lengths 0–257, embedded zeros, exact boundary matches, misses and written byte values. Timings run in separate clean processes with 64 independently initialized buffers, 16 alignment offsets, five lengths, two independent data seeds, randomized five-block lane order and three observed scans after warmup. The workload includes shared operation-dispatch cost. The repeated-endpoint case contains a distinguishing middle byte. This is a deliberate stress case. Full table entries retain first-hit, late-hit and missing-key cases separately. Dynamic copies are disjoint; this experiment did not test replacing memmove.

The SIMD comparison is a diagnostic Haswell build for supported x86 machines. The production equality, substring and fill operations contain no Haswell intrinsics, CPU detection, ownership instrumentation or allocator substitutions. Native throughput measurements were taken on one x86-64 system. [Confirmation and raw results](../../benchmarks/results/experimental-providers/byte-kernels-confirm/)

The final SDK was checked a second way. The qualifier extracted the complete byte-equality, substring, and fill bodies from an actual public application's emitted LLVM, exposed the counted arguments to the same guarded-page driver, and passed all 15,480 checks. The same LLVM compiled to AArch64 and RV64 assembly with the pinned Zig toolchain. Native timing and execution were limited to x86-64. For reproduction use the final sealed compiler and the public workload LLVM as inputs to `python3 -B experimental/byte-kernels/check-release.py COMPILER APPLICATION.ll .build/byte-replay --cross-codegen`. [Integrated verification](../../benchmarks/results/experiments/fundamentals-2026-11-28/byte-qualification.json) · [Cross-target code generation](../../benchmarks/results/experiments/fundamentals-2026-11-28/cross-codegen.json)
