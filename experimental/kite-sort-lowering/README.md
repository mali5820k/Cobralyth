# Kite placement of constant loop modes

The qualified compiler calls one partition body with two different constant boolean modes. Optimized LLVM retains a branch on that argument for every element. The x86-64 inner loop in the scalar partition contains `testb $1, %r9b` followed by a conditional jump before the pivot comparison. The same dispatch survives in the record and string specializations.

The isolated patch records a boolean literal on its typed Kite SSA value. At a direct call inside a loop, it looks for a literal supplied to a boolean formal that controls an inner conditional in the callee. A bounded placement hint lets LLVM see this constant inside the callee. The candidate limits each callee to 256 source tokens and expenditure to 512 tokens per caller. This is a profitability heuristic. LLVM receives the actual body with all effects, including reassignment of the formal. It keeps the original exception and bounds-check behavior. This Kite code was independently developed for Clyth. The measured application contains Rust Core and Glidesort-derived Clyth ports. Their separate notices accompany both binaries. [Sorting provenance](../sorting/PROVENANCE.md)

Six LLVM call sites gain `alwaysinline` in the measured application. Removing that attribute makes the emitted module byte-identical to the control. At `-O2`, all three shared partition bodies disappear, and the two inner kernels use their respective pivot comparisons directly. The candidate increases ELF text by 728 bytes, about 0.28%. A diagnostic trial with LLVM's whole-module forced specialization increased optimized textual IR by 34%. Adding descriptor dereferenceability in isolation left the scalar partition's bounds checks and inner dispatch intact.

## Matched Driftsort results

Both applications sort 16,384 elements using identical source, input, comparator, stable ordering and publication. CPU 0 hosted eight interleaved pairs per input seed with balanced first position. Each process checked the output and ran one warm iteration and three timed observations. Each ratio below is the median of the within-block candidate/control ratios. Lower is faster. The two columns use independent input and schedule seeds.

| Input | Element | Seed 173 | Seed 541 |
|---|---|---:|---:|
| Full-width random | int32 | 0.881 | 0.890 |
| Full-width random | record | 0.988 | 0.990 |
| Full-width random | counted string | 0.971 | 0.969 |
| Nine repeated keys | int32 | 0.878 | 0.865 |
| Nine repeated keys | record | 1.017 | 1.006 |
| Nine repeated keys | counted string | 0.958 | 0.964 |
| Sorted runs of 128 | int32 | 1.022 | 1.027 |
| Sorted runs of 128 | record | 1.013 | 0.995 |
| Sorted runs of 128 | counted string | 0.991 | 0.992 |

Full-width random integers dropped from about 51.4 to 45.8 ns/element. The results support keeping the placement experiment available for this partition kernel. The sorted-run integer regression reproduced at both seeds. Production qualification would require a demonstrated benefit on the algorithm actually selected for the public API. [Raw samples, hashes and absolute times](../../benchmarks/results/experimental-providers/kite-loop-mode-20261128/)

## Bounds and ownership

The partition's first source bound and its two destination bounds survive. Eliminating these needs a separate relational proof. On the input interval `[lo,hi)`, require `0 <= lo <= hi <= src.size()` and `hi-lo <= scratch.size()` using wide arithmetic. At loop entry the destination cursors satisfy `right-left == hi-i`. Each iteration advances exactly one destination cursor inward and increments `i`, preserving the equation. Consequently a taken iteration has space for either write. This proof needs stable descriptor identity and extent across every callback, including aliases and mutations reachable from it. On a failed entry precondition the original checked sequence must retain its partial writes, comparison side effects, failure position, and cleanup. The current candidate asserts none of these missing facts. In the lexical comparator, the optimized loop already reads both counted strings directly, with no clones or allocation calls. Its two projected outer slots and byte-loop exit conditions remain observable.

The independent dispatch fixture checks mutable formals, dynamic-mode calls, and the exact out-of-range message. The sorting ownership harness passed 938 executions covering live identities, stable order, comparator failure, allocation failure and cleanup. The stale-view control was rejected. Two consecutive isolated candidate self-rebuilds produced byte-identical LLVM and native compilers. Both generations used local copies of the release launcher and the qualified release's native assets. A fresh Go-seed bootstrap and production qualification were outside this experiment. [Validation receipt](../../benchmarks/results/experimental-providers/kite-loop-mode-20261128/validation.json)

## Reproduction

From the project root, choose fresh paths for the build and measurement directories. The archived application pins the precise source used for both lanes. The build needs the indicated qualified release, its pinned Zig toolchain, Python 3, and GNU patch.

```sh
mkdir -p .build/kite-loop-replay
gzip -dc benchmarks/results/experimental-providers/kite-loop-mode-20261128/ports.clyth.gz > .build/kite-loop-replay/application.clyth
python3 -B experimental/kite-sort-lowering/build_candidate.py .build/kite-loop-replay/build .build/kite-loop-replay/application.clyth
python3 -B experimental/kite-sort-lowering/compare.py --area .build/kite-loop-replay/build --out .build/kite-loop-replay/timing --cpu 0
```
