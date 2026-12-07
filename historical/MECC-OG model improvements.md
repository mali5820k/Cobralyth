# MECC-OG model improvements

Design guidance for Sol, 2026-11-13. This document describes the ownership and IR direction, how to select useful performance work, and how to evaluate experiments. It is a design reference, not another checkpoint or a claim that the proposed changes are implemented. `NEXT-PHASES.md` remains the implementation handoff and source of current validation status.

## Recommendation

Preserve MECC OG's single-owner semantics, but redesign the compiler representation wherever it loses the facts needed to implement those semantics efficiently. The objective is to prove lifetimes across complete operations and emit only the unresolved runtime obligations.

**Rewrite the affected ownership-bearing Core/Kite representation and lowering together if necessary. A full IR-engine rewrite is justified only when concrete fixtures show that extending the existing representation cannot preserve the required facts and control flow without competing analyses or repeated reconstruction.**

The evidence supports an ownership/transport architecture change. It does not yet establish that every scalar optimization, CFG utility, parser, type checker, or backend component needs replacement. Preserve useful, verified machinery where it can consume the new contract. This must not become an indefinite sequence of adapters around a representation that fundamentally erases provenance.

## Preserve the language contract

- Every entity has exactly one owner. Other references are borrows or views.
- Moves transfer ownership; copies establish the independent ownership required by the language's copy rules.
- Proven locals, unique owners, and bounded borrows lower to ordinary storage, pointers, and deterministic cleanup.
- Promotion requires a concrete lifetime obligation and a recorded reason. An unresolved case may require an OG dynamic guard, or a diagnostic where no valid mapping exists.
- Do not introduce retain/release, owner counters, shared ownership, MECC v1.x solver selection, or legacy runtime fallback.
- Preserve backing identity, valid lifetime boundaries, source evaluation order, diagnostics, and exactly-once destruction, including exceptions and outstanding asynchronous work.
- Keep the native H2O source fixed during compiler experiments and faithful to the pinned upstream implementation. Correct library divergences separately and measure them separately.

C's hot paths are useful code-generation and performance comparisons. They do not supply a lifetime proof by themselves. Prove the corresponding Clyth backing and escape behavior, then compare the resulting work.

## Why the current cost is architectural

The recorded promoted baseline is approximately 55,498 requests/s against 357,018 for C H2O on the matched plaintext HTTP/2 workload. The target is 360,000. Those are historical measurements from the retained receipts, not new measurements for this document.

The native Clyth server executes approximately 570 runtime lock entries, 1,629 lookup entries, and 169 guard creations per request. The saved CPU profile attributes approximately 38.8% of samples to OG metadata/cleanup and 32.5% to synchronization. These are overlapping mechanisms in the same call chains; do not add independent attribution reports as though they describe disjoint work.

Much of this is repeated transport of the same backing through helper parameters, local aliases, output fields, and cleanup frontiers. It is runtime bookkeeping emitted by the compiler, not the compile-time ownership solver consuming request CPU. Making the solver faster helps compiler build time; making its proofs more complete can remove server work entirely. Measure those outcomes separately.

The current experimental anchor certificate illustrates the distinction: it reduced guards from 29 to 26 in a matched focused fixture, but admitted no new H2 sites. All 37 H2 LLVM units and the release executable remained identical. It is useful groundwork, not an H2 speed improvement.

## Improvements to the ownership representation

### 1. Give ordinary backing an explicit identity

Ordinary local records, arrays, and buffers need compiler-visible backing references even when they have no runtime OG entity. A Boolean saying that a pointer is an ordinary borrow cannot establish which object keeps it alive.

Represent at least:

- The declaration or allocation origin.
- The activation or symbolic activation context.
- The projected field/element path.
- The current storage generation or abstract memory version.
- The owning cleanup obligation.

Keep object identity separate from lifetime-region placement. Equal regions do not make objects identical, and distinct formal parameters do not establish disjointness. At joins, preserve possible origins rather than silently selecting one. Loop versions must have a finite abstract representation; a static call-site identity is not the identity of every dynamic allocation made there.

The demonstrated escaping-local cases require a proven transfer, explicit lifetime extension, or a diagnostic. Suppressing cleanup to make them pass would create leaks. This correctness repair is also necessary groundwork for proving that HPACK's ordinary scratch record anchors its temporary views.

### 2. Reuse one sufficient anchor across several borrows

A borrow does not inherently require a new runtime registration. Several borrows can share an existing sustaining anchor when the compiler proves that anchor covers their complete use intervals.

An anchor certificate should identify the backing, the owner or existing guard, the relevant generation, the covered uses, and the events that invalidate it. Dominance alone is insufficient: the anchor must also survive every path to the last use, including exceptions, replacement and reentrant calls.

For HPACK, the intended chain is:

1. The decoder establishes the name/value backing and publishes it to scratch fields.
2. Parser-local views reuse those fields' valid anchors.
3. A retained header/request establishes its required obligation before scratch protection ends.
4. Scratch replacement invalidates only borrows whose required interval crosses that replacement.

Do not remove the source guard merely because duplicate local guards are unnecessary. Likewise, eliminating a local guard must not erase metadata needed for a later publication.

### 3. Track slot generations and precise effects

Separate these facts explicitly:

| Fact | Question answered |
|---|---|
| Backing identity | Which object or allocation does this reference designate? |
| Ownership | Which single owner is responsible for destruction? |
| Borrow validity | What keeps this backing alive through this use? |
| Slot generation | Has the storage supplying this reference been overwritten? |
| Cleanup obligation | Which path must discharge which responsibility? |

A write to one field should invalidate proofs that depend on that field and generation. It should not automatically invalidate every unrelated borrow in the function. Conversely, an unmodelled write must not be treated as no write.

Cover ordinary member stores, `*slot`, raw pointer indexing, casts, erased pointers, address exposure and helper-mediated writes. Propagate explicit unknown effects when exact mapping is unavailable. The saved raw-slot counterexample currently demonstrates why the experimental optimization cannot be enabled by default.

Use memory-version information attached to typed operations and CFG edges. A whole-function “stable field” flag is too coarse for a parser loop that reads a field safely after one decoder call but replaces it on the next iteration.

### 4. Carry lifetime effects through calls

Summaries should distinguish reading a backing, changing bytes, replacing a pointer slot, retiring an owner, returning a borrow, publishing a reference, and retaining it beyond the call. Treat unknown effects explicitly.

Substitute actual arguments into formal backing/projection relations. Include receivers, aggregate outputs, recursive calls and exceptional continuations. Preserve left-to-right argument evaluation: a later argument can replace backing used to compute an earlier one.

Use deterministic dependency worklists and recursive SCCs. Facts and versions need finite abstractions, with explicit conservative failure when a budget is exceeded. Derived reconstruction must not masquerade as a new input mutation, and revisiting a node requires a real relevant delta.

### 5. Emit runtime metadata only where demanded

Keep statically established backing and anchors in compiler facts or generated SSA values. Do not populate a runtime table merely so the next helper can rediscover the same answer.

Where dynamic transport remains necessary, carry the backing through an explicit private result/call ABI rather than an ambient side channel. Preserve guards for eviction, owner replacement, escaping callbacks, unknown effects and outstanding writes when the proof requires them.

The strongest result is disappearance of the entire lookup–guard–cleanup sequence. Faster hash tables and locks improve the remaining dynamic path, but should follow elimination of unnecessary operations.

## What Core/Kite must be able to express

The production middle end needs one authoritative ownership contract shared with lowering. The following are proposed conceptual records, not a claim that these types already exist:

| Record | Required content |
|---|---|
| `BackingRef` | Origin, activation context, projection, generation, possible alternatives |
| `OwnerObligation` | Unique owner, transfer rule, destruction action and frontier |
| `BorrowProof` | Backing, sustaining anchor, covered use interval, invalidating effects |
| `EffectSummary` | Reads, replacements, retirement, publication, retained calls, unknown effects |
| `LoweringPlan` | Native storage/pointers, transfers, necessary guards, cleanup on each exit |

Backing and obligation information must survive calls, phi nodes, aggregate copies, projections, inlining and lowering. A transformation either preserves the relevant certificate, updates it with a checked rule, or invalidates it. Lowering must not guess from null custody, register spelling, or an Estate-shaped value.

Normal, exceptional, cancellation, reentrant and asynchronous continuations must have explicit cleanup behavior. A verifier should reject missing discharge, double discharge, stale generations and uses outside an anchor's valid interval. Separate runtime obligation verification from the extractor's claim that it covered all source effects.

## What the inspected source actually establishes

These observations motivate the redesign; they are not proof that the entire engine is unusable. Paths are under `compiler/clyth/bootstrap-v1/internal/compiler/`.

- `core/core_ir.clyth` already has typed SSA values, CFG blocks, projections, calls, borrow operations and source spans. These are reusable foundations.
- `CoreValue.borrow_root` and flags such as `borrowed_parameter` provide some provenance, but do not by themselves represent the complete backing/generation/cleanup contract described above.
- `CoreFunction` still contains an `OwnershipV3Graph*` field. Its presence alone does not establish that production OG invokes the old solver. Audit actual callers and consumers before removing or replacing it.
- `lowering/og_lowering.clyth:147` rejects a live Core `Call` with `live call ABI/effects`. `lowering/llvm_lowering.clyth:1047` then discards that Core body and uses source lowering. This is a concrete admission boundary that prevents existing scalar IR machinery from automatically solving the complete ownership path.
- `core/core_state_ownership.clyth` has a `CoreRetainedMachine` verifier, but its own contract states that no production extractor supplies those graphs yet. Passing its self-tests is not permission to omit production cleanup.
- `lifetime/lifetime.clyth` stores ordinary-borrow information as `value_borrow`; the saved ordinary-address escape cases demonstrate missing backing transport beyond that Boolean.

Do not solve these limitations by simply deleting admission checks or marking effects complete. Replace the missing facts and verify the consuming path.

## When to extend, replace a subsystem, or rewrite Core

| Evidence from executable fixtures | Appropriate response |
|---|---|
| One absent effect, provenance field or verifier rule; the IR otherwise carries the operation correctly | Extend the representation and repair that boundary. |
| Ownership extraction and lowering maintain conflicting interpretations or repeatedly reconstruct lost facts | Replace that ownership/transport subsystem and its lowering together. |
| The CFG/pass architecture cannot preserve backing, versioned memory and cleanup across ordinary calls and exceptional paths without a parallel hidden IR | Replace the affected Core/Kite engine around an explicit contract. |

The recommendation is to start with the ownership-bearing middle end and lowering as one vertical slice. Use the HPACK decoder-to-parser transport plus the escaping-local and indirect-write counterexamples as architectural acceptance tests.

If the current IR can carry that slice with explicit operations and verifier-enforced invariants, keep extending it. If it repeatedly requires source-only reconstruction, duplicate analyses or bypassing Core, stop adding adapters and replace the relevant engine. A rewrite decision should name the operation that cannot be represented, the information lost, and the failing production-entry fixture.

Do not require an up-front rewrite of parsing, type resolution, module loading, target selection or linking unless the demonstrated boundary failure actually reaches those components. Preserve mature scalar optimizations when their assumptions remain valid under the replacement.

### Rewrite/migration gates

1. Freeze the existing promoted compiler, runtime, frozen H2 source and reproducible failures.
2. Define the new source-to-IR and IR-to-lowering contracts, including unknowns and failure behavior.
3. Implement one complete slice: extraction, analysis, verifier, lowering and cleanup. A data structure without a production consumer is not completion.
4. Compare normalized ownership decisions, diagnostics, backing identity and cleanup against hand-checked fixtures. Include counterexamples and exceptional paths.
5. Route the covered production paths through the replacement. Keep an explicit unsupported path until it is migrated; never silently fall back to MECC v1.x.
6. Remove superseded ownership implementations once their callers are migrated. Avoid permanent competing sources of truth.
7. Run the full correctness suite, public self-rebuild, convergence and zero-live checks. Then benchmark matched frozen H2 inputs and promote only validated results.

## Work selection: favor the largest recurring cost

Start with HPACK decode, scratch/output transport and header completion. Once that chain materially improves, reprofile scheduler links and request/response completion.

| Prioritize | Defer |
|---|---|
| Exact backing and mutation facts that unlock a whole hot path | Polishing the current lexical-anchor prototype despite its zero H2 admissions |
| Removing repeated metadata transport across helper boundaries | Further runtime mutex/hash-table/allocator tuning before redundant calls disappear |
| Ownership plans consumed consistently by Core and LLVM lowering | Raising worker counts to address single-request runtime overhead |
| Preserving required guards at the actual lifetime frontier | Removing entry guards alone or treating region equality as object identity |
| Identical-library compiler comparisons | H2 algorithm/buffer changes mixed into compiler experiments |

Before a new full benchmark, require an attributed recurring cost, a concrete redundancy proof, positive and negative fixtures, changed optimized LLVM/machine code and lower executed work counts. Static call-site reduction alone is insufficient. Unchanged output is a reason to skip the throughput rerun.

## Testing and reversion without churn

Separate changes by purpose so that a failed optimization does not force deletion of a correctness fix or useful foundation.

| Change type | Acceptance rule |
|---|---|
| Correctness repair | Retain a demonstrated semantic repair when regressions pass; document and investigate performance costs separately. Do not restore unsafe behavior for speed. |
| Enabling infrastructure | Keep isolated and disabled where necessary until the dependent optimization is complete. Name that dependency and its acceptance test. |
| Performance optimization | Promote only after matched measurements show reproducible benefit with correctness and convergence preserved. |

For each experiment:

1. State the prediction: which operations disappear on which executed path, and what new work replaces them.
2. Define the smallest complete implementation that can deliver the benefit. An unfinished proof pipeline may add analysis without removing runtime work.
3. Validate focused semantics, then IR, then dynamic counters, then clean timing. Keep instrumentation separate from timing.
4. Investigate regressions before reverting: distinguish noise, extra compiler work, extra runtime work, generated-code effects and incomplete integration.
5. Choose a bounded outcome: finish the named dependency, retain the experiment disabled, or reject it with evidence. “Faster later” requires a concrete next change and a measurable gate.

Preserve the first failure and a small reproducer. Revert the failing optimization independently of prerequisite correctness changes. Retaining experimental work does not mean accumulating unbounded inactive build trees; keep the source, fixtures and essential receipts, and delete regenerable caches and superseded binaries.

Promotion requires unchanged language behavior, expected diagnostics, backing identity and exactly-once cleanup; zero live obligations at audited shutdowns; matched public compiler self-rebuild convergence; and a measured end-to-end benefit. Optimized LLVM may intentionally differ from the old baseline. Equivalent builds of the same new implementation must remain deterministic.

## Immediate instruction for Sol

Use `NEXT-PHASES.md` for exact commands and artifact locations. Close the raw-write mutation hole before enabling the current experiment. Then represent ordinary scratch backing and precise output relations, and carry those facts through the complete HPACK helper chain into lowering.

If the existing Core/Kite architecture cannot carry that contract, rewrite the affected ownership IR and lowering together. Evaluate that decision against the executable slice above, rather than continuing a sequence of local exceptions or abandoning verified prerequisites after each incomplete performance result.
