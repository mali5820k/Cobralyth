> Historical input-checkpoint report. Current results and limitations are in `../closure-finish/REPORT.md`; historical result trees are not included.

# MECC OG source-derived closure — incomplete milestone

Baseline: Clyth_MECC_OG_Experimental_Checkpoint_2026-11-01.tar.gz.
Session started 2026-11-01 16:05:06 UTC. Production settings unchanged: Zig 0.16.0, Core, LLVM O2, no LTO, MECC, four backend workers. OG remains experimental; production ownership selection is unchanged.

## Retained changes

- Separate source borrow dependencies from ownership/ABI-region compatibility. Project dependencies across source calls and select a common source region for closed borrow cycles. No runtime graph collector was added.
- Track exact field-owner/slot identities, replacement generations, nested backing receivers, borrowed owner aliases, and source-private construction origins. Import callee mutations before relying on field closure; unknown mutations retain fallback.
- Propagate origins to a fixed point before exposure/publication. A caller's later publication does not retroactively publish an earlier fresh callee generation; borrowed arguments still carry backwards exposure.
- Distinguish a duration-bounded pointer-result observation from a genuinely nonretaining call. This preserves conservative return/foreign fallback while avoiding redundant entry custody in closed observer probes.
- Add guard-reason diagnostics and source regression fixtures. Neither the OG ownership model nor dynamic runtime was modified. Runtime source and model hash comparisons are in results/source-changes.json.

Rejected: merging an ordinary one-way retained child with a fresh sibling. It delayed an unrelated destructor in promotion_split. That rule is absent; cycle closure does not authorize general one-way region retention.

## Validation

The 13 new closure fixtures, 34 existing OG language fixtures, and 12 native-Core fixtures pass. Replacement, destructor mutation, nested backing, later publication, returned aliases, and exceptional cleanup have negative/conservative coverage. Native runtime ASan/UBSan tests pass; host LeakSanitizer was unavailable, and explicit live-state checks were used.

Production self-host convergence passes: all 95 LLVM units and stripped executables match, including j1/j4. This is not OG-hosted self-host convergence. Fixed-generator OG j1/j4 target equivalence also passes: 95 exact LLVM units, stripped executable equality, and both actual target Core self-tests zero-live. This does not execute full OG-hosted self-compilation. Exact receipts are in final-og-target-equivalence.json.

Actual OG-hosted Core self-test now has zero live Entities/regions/guards (baseline 1050/172/1478). However, a real OG-hosted compiler invocation compiling a small file still exits with live ownership state. The final exact-source target exits with 18,856 live Entities, 3,420 closing regions, and 56,119 dynamic guards (35,443 cross-region guards; 47 external-root guards). The final probe and exact counts are in hosted-small-compile.json. Reproduce with og/closure/scripts/hosted_cleanup_probe.py. Therefore the requested compiler-wide strict zero-live prerequisite is NOT satisfied, and full OG self-host convergence is NOT claimed.

H2 correctness checks pass: reentrant behavior, 0/20/40 headers, pending dynamic eviction, pipelining, repeated connect/close and shutdown. These are bounded regression checks, not a full upstream parity or long-running stress certification.

## Single matched H2 batch

Same H2 source/runtime, original OG generator versus new source-closure OG generator. Five interleaved pairs, one pinned server CPU and separate pinned client CPU, HTTP/2 plaintext, pipeline 16, 480 requests/process. Timing uses uninstrumented binaries; N/2N accounting uses separate instrumented binaries. This is a bounded diagnostic, not saturated throughput or C parity. It was run once after focused validation, despite the still-failing compiler-wide cleanup prerequisite, to close the session with an explicit performance result; no subsequent optimization loop followed.

| Metric/request | Before | After |
|---|---:|---:|
| Static owned Entities | 0 | 0 |
| Static borrow events | 25 | 25 |
| Dynamic EC guards | 385.48 | 385.52 |
| Metadata operations | 4503.31 | 4504.16 |
| Cleanup-region visits | 6808.01 | 6808.73 |
| Allocations | 936.91 | 937.04 |
| Median req/s | 1105.11 | 1107.92 |

There is no measurable structural H2 win. Small accounting differences are startup/slope noise; all 36 generated H2 LLVM units are identical after removing new reason comments. Timing ranges overlap (before 1014.89–1226.12; after 1048.20–1121.75 req/s).

## Remaining boundaries

1. `core/og_source.clyth::og_source_program` initializes cleanup/backing completeness through `og_source_trivial_cleanup`. Pointer-bearing fields, intrinsic string/container backing, and nontrivial effects fail this admission before source region/slot facts can authorize native cleanup. The new source closure does not yet connect those complex graphs to executable native cleanup; H2 remains guarded. Do not reinterpret unknown proof as evidence of true shared ownership.
2. All 1439 generated guard-capable sites are inventoried, not dynamically sampled: 405 entry-effect sites, 79 receiver-effect sites, 299 slot/generation/alias/backing sites, 371 aggregate-copy sites, and 285 aggregate-slot sites. Baseline has the same total; the new labels refine the old 783 combined sites. These are static sites, NOT frequency-weighted per-request failure counts.
3. Actual compiler compilation still retains closing regions and cross-region borrows. The exact responsible source graph was not fully isolated in this pass. The zero-live Core result must not be generalized to complete compiler shutdown. Continue with the saved failing probe before claiming OG-hosted zero-live or convergence.

This checkpoint is a source-closure/compiler-Core-cleanup milestone, not a successful H2 static-elision result or release certificate. No H2-specific rules, runtime table optimization, reference counting, or shared ownership were added.

## Recovery

See results/*.json for source hashes, exact validation scopes, failed compiler invocation, paired timing/accounting, and every generated guard-capable site. Source/tests/scripts/results only are archived. Rebuild with the existing pinned Zig 0.16.0 bootstrap; no generated compiler binary is included. Restore validation passed: archive extraction, all 338 compiler source files compared byte-for-byte, canonical compiler rebuild, Core self-test, and all 13 closure fixtures. See results/restore-validation.json. Final archive creation also re-extracts and hash-checks every included file.

Stopped 2026-11-01 19:00 UTC. No optimization continued after final measurement/validation.
