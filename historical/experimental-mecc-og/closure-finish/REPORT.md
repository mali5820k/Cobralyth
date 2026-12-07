# MECC OG cleanup checkpoint — objective incomplete

Started 2026-11-02 03:51:11 UTC. Baseline: `Clyth_MECC_OG_Source_Closure_Checkpoint_2026-11-01.tar.gz`. Zig 0.16.0, Core ON, LLVM O2, LTO OFF, MECC ON, four backend workers. OG model/runtime and production ownership selection remain unchanged.

## Retained changes

- Read-demanded source field projections, exact object identity, initialization order and replacement invalidation. Borrowed negative argument domains survive source-call propagation. Synthetic projections do not recursively expand whole producer trees.
- Owned aggregate projections now retain their cleanup obligation through the full expression, including branches, loops, exceptions and nested lambdas. Kept Core projections no longer orphan the owned temporary.
- Synthesized Map setters preserve caller ownership of coerced RHS temporaries until consumption/discard.
- Raw aggregate copies bind copied custody to the destination's actual owner and clean up fresh RHS temporaries. This does not claim to fix every pre-existing native backing replacement leak.
- Actual OG convergence validation now requires zero-live shutdown of every generator invocation; target Core tests alone cannot establish convergence.

## Actual compiler accounting

Whole small-source compiler invocation; these are **not H2 per-request metrics**.

| Metric | Baseline | Retained, freshly rebuilt |
|---|---:|---:|
| External roots | 47 | 0 |
| Live Entities | 18,856 | 18,855 |
| Live regions | 3,420 | 3,419 |
| Unresolved cleanup guards | 56,119 | 56,079 |
| Cross-region guards | 35,443 | 35,450 |

All remaining regions are closing. Eliminating external roots did **not** solve cross-region ownership cycles or materially improve static ownership coverage. This pass does not meet the requested completion criterion.

## Validation

74/74 retained executable fixtures PASS (34 language, 13 prior closure, 12 Core-native, 15 new cleanup/source cases). Nine emitted-code ASan probes with runtime ASan/UBSan PASS, one execution per fixture; this is bounded coverage, not long stress. Independent single/threaded runtime sanitizer and expected-assertion tests PASS. Host LeakSanitizer is unavailable; explicit ownership indexes are checked instead. Default production LLVM is byte-identical in 46 matched fixtures.

The source archive was extracted into a fresh directory, rebuilt with the pinned recovery toolchain, used to generate an OG target (not an OG-hosted self-compilation), and the focused tests repeated. All 520 compiler/module/runtime source files matched. Actual restored OG Core self-test has **0 Entities / 0 regions / 0 guards**. Actual restored compilation still fails the strict zero-live audit above. Full actual OG self-host convergence and actual j1/j4 convergence were **NOT RUN** because the prerequisite fails. Earlier fixed-generator equivalence is not substituted for them. No new release certification is claimed.

## Rejected attempt

Broader by-value pointer-slot and receiver-projection lineage passed 80 focused fixtures, nine sanitizer probes and 46 default-codegen comparisons, but the actual OG Core test retained 19 Entities / 2 regions / 19 guards. Its small compilation still retained 18,861 Entities / 3,613 regions / 56,059 guards. Its OG target build took ~562 s, versus ~229 s for the retained restore build; source-region closure alone took ~476 s. It was reverted. The inactive patch and concise evidence are in `og/closure-finish/rejected/`; pending fixtures are intentionally outside accepted manifests.

The diagnostic Core cycle has four cross-region edges from `clone_type` and `specialize_type`, involving `SemanticType.callable`, return type and parameter/backing storage. Do not regain zero-live by blanket backing purity or broad region merging.

## Exact remaining boundary

`core/og_source.clyth::og_source_program` still sets `cleanup_complete` from `og_source_trivial_cleanup`, sets `backing_complete = cleanup_complete`, and calls `og_require_guard` when that admission fails. Pointer-bearing/container/string/nontrivial types therefore remain guarded before a complete native ownership/cleanup plan is constructed. `og_source_origins` still treats member, indexed and call provenance as unresolved in the general path. Region/slot facts in the estate carrier are **not a complete ownership-socket certificate for this admission**.

The missing work is to carry returned-parent, field/indexed-copy, nested backing and generation lineage into the existing OG source graph, prove every borrow endpoint and cleanup/publication frontier, and then authorize executable native cleanup. Further carrier-region joins alone will not resolve this selection path. Runtime/model redesign or a collector would conceal this gap.

## H2

No H2 rebuild, accounting or benchmark was run. The strict compiler prerequisite failed; no material H2 static-coverage improvement is claimed. Current per-request Entity/borrow/guard/metadata/region/allocation metrics and req/s are **NOT MEASURED**. `results/h2-status.json` labels earlier checkpoint accounting as historical only.

A pending diagnostic, `default_initializer_cycle.clyth`, exposes existing ignored literal field-initializer behavior. It is not an accepted test or a new semantic change.

## Recovery

Source, tests, scripts, concise results and this report only. No binaries, build trees, LLVM dumps, large logs, toolchain or restore receipts. `og/closure-finish/scripts/build_compiler.py` takes explicit recovery compiler/Zig paths. Use `og/closure/scripts/hosted_cleanup_probe.py` before attempting strict `og/scripts/convergence.py --mode og`. Accepted manifests are language/cases.json, core_native/cases.json, closure/tests/cases.json and closure-finish/tests/cases.json. `pending-lineage-cases.json` requires the rejected/incomplete work and is not green in the retained source.
