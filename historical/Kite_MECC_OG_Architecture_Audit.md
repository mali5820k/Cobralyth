# Kite / MECC-OG — Source-grounded architecture audit and redesign handoff

**Basis:** `Clyth latest.tar.gz`, self-hosted source under `compiler/clyth/bootstrap-v1/internal/compiler/`, plus `NEXT-PHASES.md`. **Status:** targeted structural audit; not a complete function-by-function dependency review. No source modified, no compilation or benchmark run.

## Decision

Proceed with an architectural redesign **of the Core/MECC-OG boundary**, not another incremental proof-elimination campaign. Do not assume the entire Core engine requires replacement. Preserve frontend semantics and MECC-independent optimization passes only after classifying their dependencies. MECC-OG remains foundational, not an optional postprocessing pass.

## Verified source observations

1. `core/core_ir.clyth:90-130`: `CoreFunction` combines general SSA/CFG/pass state (`values`, `blocks`, `passes_done`, `graph`, `loop_facts`, etc.) with `OwnershipV3Graph* ownership`, `ownership_values`, `custody_demand`, `custody_parameter`, `mecc_enabled`, and `borrow_storage`. This is representational coupling, **not by itself evidence of incorrectness**.
2. `core/core_passes.clyth:22-64,100-192`: pass input collection, absence certification, use rewriting, storage forwarding, local CSE, CFG simplification, single-store promotion and jump threading coexist in the Core optimizer. Their precise ownership assumptions require a per-pass audit.
3. `core/og_source.clyth:83-104`: source facts are revision-checked and `og_source_static_allocation` requires source, cleanup and backing completeness, no guard, and static transport. `og_source_native_lexical` further checks owner constraints.
4. `core/og_source.clyth:169-201`: provenance is reconstructed from AST expression kinds, including member, index, assignment, cast and call; `EXPR_CALL` relies on projected call generation rather than simply unioning allocation sites. This is a key candidate for migrating to normalized Core-based memory/identity facts.
5. `core/og_source.clyth:245-325`: unresolved call effects, container replacement, mutable slots, address exposure, implicit operators and cast provenance lead to explicit guard decisions. These are legitimate conservative boundaries, but their timing and granularity should be audited.
6. `lowering/og_lowering.clyth:212-240,322-355`: `og_native_allocation` and `og_core_native_rejection` gate native lowering, while native values are marked with custody set to `null`. This indicates a proof-to-lowering bridge, and the source must be traced to establish whether ownership decisions are sufficiently early.
7. `NEXT-PHASES.md:720-744`: symbolic list/tree induction is population-independent **after entry-shape establishment**, but the source producer still uses closed exact-backing groups of at most 64 source allocations. Runtime-created H2 scheduler populations remain outside full proof admission. Latest documented compiler changes did not change H2 output.
8. `NEXT-PHASES.md:361`: pinned C scheduler stores anchors inline; frozen Clyth port uses an array of pointers and 65 separate allocations. This is a **source representation confounder** and must not be counted as MECC overhead.

## Working diagnosis (hypotheses, not yet proven)

- General-purpose optimization, source-level provenance reconstruction, legacy custody state, and OG native-admission logic may be coupled too closely for a clean staged optimizer.
- Source-expression-based provenance can force repeated reconstruction of facts that a canonical memory/identity graph might represent once.
- The scheduler proof's entry-admission limitation, rather than the inductive loop body itself, may be the immediate reason recent proof additions yield byte-identical H2 binaries.
- Throughput loss cannot yet be attributed quantitatively to guards/locks alone; port layout, runtime allocation, inlining and codegen must be separated.

## Target staged architecture

1. **Frontend:** preserve lexer, parser, AST and semantic behavior; keep C import semantics faithful, including explicit frees and aliasing.
2. **Canonical Core:** typed CFG and SSA with verified dominance/PHIs; normalize projections, aggregate copies, allocation sites, calls, effects and exceptional control flow. Make the representation independent of MECC 1.x custody policy.
3. **Early generic optimization:** SCCP, scalar simplification, dead pure computations, CFG cleanup, safe loop transformations. Never discard externally visible effects or ownership-relevant operations on the assumption they are dead.
4. **Ownership preparation:** allocation/instance identity (including generations), field-sensitive alias sets, memory versions, escape and interprocedural effect summaries, symbolic container shape constraints. Build analysis on Core rather than repeatedly rediscovering facts from source expressions.
5. **MECC-OG inference and transformation:** one logical owner, borrowed views, transfer, region/container promotion, lifetime/cleanup frontiers, callback and thread effects. Produce explicit proof obligations and conservative fallback for unresolved semantics; no invented locks merely because aliasing exists.
6. **Ownership-aware Core optimization:** simplify operations using verified ownership facts, specialize calls, erase compile-time sockets, and lower only necessary dynamic management. Recompute invalidated facts through a bounded pass manager.
7. **LLVM lowering and -O2:** emit semantically equivalent LLVM IR; preserve required atomics, volatile, external effects and destruction.

### Contracts

- **Canonical Core:** all source-visible memory effects and exceptional exits preserved; every value has a valid definition and dominance relation.
- **Ownership Core:** allocation identity distinct from pointer value; pointer copies do not create allocations; explicit generation identity for reuse; unknown effect remains unknown.
- **Resolved Core:** every destruction/transfer is justified, every live borrow remains valid, every fallback has a documented reason; no unjustified runtime custody operation.
- Passes must declare required and preserved analyses, and invalidate revisions when mutating relevant IR.

## Required complete audit before implementation

For **every** relevant Core/OG pass, record: source file/function, input/output IR assumptions, MECC 1.x dependency, OG dependency, memory/exception effects, analysis invalidation, stage assignment, preservation/rewrite/removal decision, and tests. Trace at least one scalar, local allocation, aggregate copy, field borrow, return projection, container transfer, list reparenting, callback, and cross-thread case from AST through emitted LLVM. Identify the exact sites emitting locks, guards and custody operations and record their upstream decisions. Inspect all references to `core_ownership_v3*`, `core_deferred*`, `og_source*`, `og_owned*`, `og_shape*`, `og_lowering*`, and Core pass invocation sites.

## Implementation path (architectural milestones, not micro-optimization loops)

**M0 — Source map and contracts:** full pass inventory and call graph; concrete ownership invariants; classify reusable versus legacy bridges; produce redesign specification before changing production behavior.

**M1 — Canonical Core preparation:** implement/repair SSA, memory-effect and allocation identity representations, including field projections, copies, PHIs, calls, generations and exceptional exits; add verifier and IR dumps. Preserve baseline lowering while building this foundation.

**M2 — Ownership-ready representation:** replace source-expression reconstruction with Core-derived ownership facts; introduce interprocedural summaries and symbolic topology contracts. Maintain one coherent allocation identity across aliases and copies.

**M3 — OG solver and transformation:** infer owner/borrow/transfer/retirement/region relationships; represent unproved cases explicitly; prove loops/callbacks compositionally where possible. Do not silently change C semantics or turn unknown ownership into assumed safety.

**M4 — Resolved lowering:** emit LLVM from verified ownership-resolved Core; remove legacy custody bridges from the new authoritative pipeline, retaining checkpoint-only recovery. Guard and lock emission must have traceable proof failures or explicit synchronization requirements.

**M5 — Validation:** run Core verifiers, existing regression tests, differential C/Clyth semantic tests, full self-hosted compiler build, frozen H2 build, compare generated LLVM and object files, then controlled throughput benchmarks. Report compiler gains separately from port-layout changes.

## Acceptance criteria

- Ownership facts do not require repeated AST provenance reconstruction after canonical Core creation.
- Pointer copies, aggregate copies, returned projections and repeated allocation generations preserve correct identity.
- Every fallback operation has a machine-readable reason and source/IR location.
- No native path is admitted without complete relevant ownership/lifetime proof.
- H2 dynamic scheduler proof is not equated with finite source-allocation enumeration.
- Source port and native C workloads are semantically and structurally compared before interpreting performance.
- Production compiler, promoted compiler and frozen H2 sources remain untouched until an explicitly approved migration step; maintain checkpoints and handoff notes in one generated directory.

## Astra instructions

Use this document as an architectural mandate, **not** as permission to begin a blind rewrite. First finish the exhaustive per-pass source audit and trace the exact Core-to-OG-to-LLVM flow. Return a proposed module-level migration map with concrete source paths, entry points, dependency edges, IR contracts, and delete/retain/rewrite classifications. Do not optimize one more guard in isolation as a substitute for that deliverable. Avoid repeated full H2 benchmarks during architecture discovery. Preserve old checkpoints; do not modify upstream or seed compiler.

## External reference

LLVM MemorySSA documentation: https://llvm.org/docs/MemorySSA.html — memory use/def/phi and analysis invalidation patterns; MemorySSA is not itself an ownership checker.
