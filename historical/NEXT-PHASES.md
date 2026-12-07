# Sol handoff: compiler proofs toward 360,000 HTTP/2 requests/s

Design companion requested by the user: [MECC-OG model improvements](MECC-OG%20model%20improvements.md). It covers ownership representation, Core/Kite rewrite criteria, work prioritization, and testing/reversion policy. This file remains the implementation handoff.

Updated 2026-11-13. This is the sole current checkpoint/handoff report. Work from the promoted self-hosted compiler; do not rebuild the Go seed for this pass. Keep H2O source fixed. This is an implementation plan with a partially tested experiment, **not a performance or promotion receipt**.

## Start here: exact current state

| Item | Current state |
|---|---|
| Production compiler | `dist/clyth/clythc`, SHA256 `3c31cc8d068af14f4b54714ef3ba9fd2bc99ab28478dd3247bbd2259c8efeea6` |
| Production runtime | `dist/clyth/libclyth_og.a`, SHA256 `9285799342541c3dbe335903f190d0fc1075bb431a3d8a4b5fb0a0ab2b17045a` |
| Production receipt | `.build/h2-output-proof/promotion-receipt.json` |
| Preserved baseline server | `.build/h2-output-proof/server-v3/program`, SHA256 `65d57491a7630a0de125c2416c125ea41c8377d2e06f019b1ca7af222e799b32` |
| Frozen library | All 49 files in `.build/h2-transport/pins/h2-source.json` still matched at the start of this experiment; `.build/h2-anchor/h2-frozen.json` records verification |
| New compiler experiment | `.build/h2-anchor/compiler-gated/program`; built by the exact production `dist/clyth/clythc` above |
| New optimization | **Disabled by default**, requires `CLYTH_OG_LEXICAL_ANCHORS=1` for focused experimentation only |
| New default fact change | Address-taking of a pointer field/element records a possible indirect slot mutation on its containing OG object |
| Promotion | None this pass. No H2 throughput improvement is claimed. Self-rebuild/convergence of these changes has not been run |

The gated compiler linked and exited successfully with zero live entities, regions and guards. Its SHA256 is `9569b4a7fe4237224e0dd6aff5c651a082fae8667859e42c4131e1b5a99c4543`; build wall time was 79.68 seconds. This was a validation build, not a clean performance comparison. Its exact command, pinned Zig and runtime hashes, flags and audit are in `.build/h2-anchor/compiler-gated/receipt.json`. The source manifest is `.build/h2-anchor/source-gated.json`.

The earlier `compiler`, `compiler-final`, and `compiler-v2` lanes are superseded experimental builds. In particular, `compiler-v2` enables the incomplete optimization without a gate. **Do not use those binaries as the next bootstrap emitter or as production.** Use the promoted compiler or the gated candidate with the gate absent. Preserve failure logs, but their build caches and obsolete executables are regenerable.

## What the measurements establish

The latest matched baseline is **55,498 req/s**, not the older 47,492 or 52,790 figures. C H2O measured **357,018 req/s** in the same experiment. The new target is 360,000; none of the changes in this handoff has a new throughput result.

| Metric | Promoted native Clyth H2O | C H2O |
|---|---:|---:|
| Throughput | 55,498 req/s | 357,018 req/s |
| p99 | 350.94 µs | 48.23 µs |
| Process CPU/request, including startup/shutdown amortization | 17.899 µs | 1.022 µs |
| User-space main-task retired instructions/request | 330,294 | 11,150 |
| User-space main-task cycles/request | 91,954 | 3,468 |

These CPU and PMU measurements have different scopes; do not equate them. Raw evidence: `.build/h2-output-proof/paired-loopback/h2o-pair.json`, `pmu/pmu.json`, `counts/results.json`, and `profile/leaf-summary.json`. The profile attributes 38.81% of samples to OG metadata/cleanup and 32.54% to synchronization. Operation counts are about 569.68 locks, 1,628.60 lookup entries, and 168.62 guards per request.

| Attributed function | Locks/request | Lookup entries/request |
|---|---:|---:|
| `h2HpackDecodeHeader` | 36 | 111 |
| `h2HpackParseRequest` | 27 | 77 |
| `h2Http2CompleteHeaders` | 15 | 30 |
| `h2ScheduleRelocate` | 32 | 76 |
| `h2Http2FinalSend` | 19 | 50 |
| `h2Http2EmitStream` | 19 | 48 |

Counts include nested runtime operations attributed to each generated call site. Do not add overlapping attribution categories. Entry guards are only part of the cost: local/result/store/clear sites account for about 188.57 locks/request, field assignment binds 121.41, metadata queries 112.22. Removing entry binders alone will not approach the target.

The baseline already eliminates unused compiler-generated `clyth_estate_target` observations in `core/core_borrow_storage.clyth`. A fresh scan found **zero unused results among 459 remaining static target-query sites**. Do not spend another pass rediscovering that optimization. `.build/h2-anchor/dead-query-analysis.json` records the check.

## Current implementation and first failures

Paths in this section are relative to `compiler/clyth/bootstrap-v1/internal/compiler/`.

- `core/og_source.clyth:608`: `og_source_fixed_pointer_slot` checks semantic declaration identity, rebinding, exposure and indirect slot writes.
- `core/og_source.clyth:617`: `og_source_stable_borrow_field` requires a recorded exact-object field read and an unchanged generation. It rejects writes through another owner of the same field: distinct parameters may alias. It also rejects unknown slot mutations.
- `lowering/og_lowering.clyth:17`: `og_local_borrow_anchored` checks the actual dominating lexical root or certified caller anchor. It is behind `CLYTH_OG_LEXICAL_ANCHORS=1`. It does not infer ownership from null custody or region equality.
- `lowering/llvm_lowering.clyth:55` and `lowering/llvm_expressions.clyth:86`: carry the certificate into local lowering. The local reuses the existing backing identity and omits its duplicate guard/root cleanup. The source field guard remains. Field target queries are retained unless the existing demand pass finds them unused.
- `lifetime/lifetime.clyth:763`: pointer-field address exposure now reaches `og_unknown_slot_mutations`, including its existing interprocedural propagation. Previously `redirect(&pair.first, replacement)` could leave the field incorrectly certified as stable.

`og/tests/h2/anchored_views.clyth` and `anchor_cases.json` cover a stable field, direct alias chain, direct replacement, local address exposure, local reassignment, indirect field replacement, two aliased parameters, and an indirect write through another helper. They check compiler admission/rejection evidence, emitted calls, executable pointer/value behavior and exactly-once cleanup. Run this separate experimental manifest with the gate explicitly set. The normal H2 optimization manifest remains production-oriented.

First failure: `.build/h2-anchor/focused/language-validation.json` shows incorrect admission of `indirect_replacement`; the harness rejected it before execution. The lifetime address-exposure change fixes that admission. The next run, `focused-v2`, cleared that safety check but hit an overly tight IR call-count assertion: the borrowed pointer return has necessary result protection and exception cleanup. The manifest now permits four `clyth_estate_store` sites in `alias_chain` and requires no batched local-root cleanup. Do not remove return protection merely to meet a call-count target. Final focused evidence is `gated-tests/language-validation.json`: the experimental fixture passed, including its admission/rejection and emitted-IR checks, exactly-once cleanup and zero-live audit. This does not certify raw indirect-memory cases.

**Still blocking certification:** `.build/h2-anchor/raw_slot_write.clyth` uses `Item** slot=cast<Item**>(pair); *slot=pair.second`. The experimental v2 compiler incorrectly certifies `view=pair.first`. Its region report contains no unknown mutation and only field reads. Saved IR/logs are `raw_slot_write.ll` and `raw_slot_write.log`. This program was compiled to IR only and was not executed. The production default is protected by disabling the experimental certificate; the missing fact still needs repair.

## Measured result of this prototype: useful proof, no H2 gain yet

A matched executable run of `anchored_views.clyth` using the **same gated compiler** and identical source created **29 guards with the gate off and 26 with it on**. Both destroyed all three entities exactly once and shut down with zero live obligations. `.build/h2-anchor/anchor-operation-comparison.json` contains the raw audits. `anchored-after.ll` and `anchored-{default,experimental}.asm` show the eliminated lookup/local-guard/cleanup sequence; the sibling-field update remains guarded. This is a focused fixture result, not a server speedup.

More importantly, an IR-only/link experiment on frozen H2 admitted **zero new anchor sites**. All **37 LLVM units and the release executable matched the promoted server byte for byte**. Evidence: `server-admission-sites.json` and `server-llvm-comparison.json`. The generated server was not executed or timed. There is no reason to spend a throughput run on this unchanged output.

This makes the next priority concrete: harden the raw-write effect boundary, then represent the ordinary scratch backing and transport the decoder's output relations. Do not spend the next pass polishing this function-wide certificate expecting an H2 speedup. The needed hot-path proof spans a specific interval between decoder completion and the next scratch replacement, not the whole parser function.

## Sol's execution order

### 1. Close the mutation holes before expanding guard elimination

Start with the raw-slot reproducer above. In lifetime fact extraction, model pointer stores through unary `*` and raw pointer indexing, not only assignments spelled `object.field`. Preserve a mutation of the actual containing object through casts and call actual substitution. If the source cannot identify the object or projection, record an explicit unknown-memory barrier that reaches callers. Missing provenance must never mean “no effect.”

Keep object identity separate from `estate_class`: equal regions do not prove aliases, and distinct formal domains do not prove disjointness. An untyped writer or unknown callback can invalidate a slot without changing the number of facts. Record the changed version/effect, not just cardinality.

Add paired cases for direct and helper-mediated `*slot`, `slot[0]`, erased/reinterpreted pointers, two aliases of one object, two genuinely independent objects, pointer-slot escape, callback replacement, exceptions, loops, early returns and source-root teardown. Preserve guards on every unproved case. Do not silently accept a bounded-analysis cutoff. First run compiler/IR rejection checks; execute hazardous lifetime cases only after the required guard is present.

**Gate:** the original unsafe raw write is no longer certified; stable controls still certify; replacement keeps old backing until the final valid use; original and replacement identities differ; each entity is destroyed once; success and diagnostic/exception exits have zero live obligations. Keep the experiment opt-in until the entire matrix passes.

### 2. Represent ordinary backing before using it as an HPACK anchor

Three existing reduced programs in `.build/h2-next/` are already known to compile unsafely with the promoted compiler: `escape.clyth`, `escape_alias.clyth`, and `escape_out.clyth`. They return or publish the address of an ordinary local record after its heap backing is freed. The generated `*-function.ll` files and `findings.json` establish this. Do not run those dangling-pointer programs.

`lifetime_binding.value_borrow` is only a Boolean. `pointer_value_allocation` has no identity for an ordinary local address, return analysis sees ID zero, and lowering emits ordinary cleanup. Null custody conflates null, native backing and missing provenance. This also prevents the HPACK scratch record from participating in a usable caller-anchor proof.

Introduce a compiler-only reference such as `(declaration, activation, projection path, memory generation, cleanup obligation)`. Carry alternatives through joins and preserve versions across replacement. Pointer fields refer to their pointee origins, not automatically to the containing record. Use declaration identity, not source names or LLVM register strings. Cross-unit summaries need stable symbolic identities, not AST pointer values copied between analyses.

For escaping ordinary backing, select a proven transfer, an explicit lifetime-extension obligation, or a clear diagnostic. Record why the extension is required. A blanket cleanup suppression, ordinary-to-managed adoption without a reason, or a `return &local` syntax-only check is insufficient. Cover aliases, aggregates, out fields, recursion and exceptional returns. `core/core_return_storage.clyth` contains reusable traversal and cleanup-transfer ideas, but its current same-type owned-value result proof does not authorize pointer returns.

Positive controls already exist: `.build/h2-next/transport.clyth` exercises recursive output transport, independent caller records, replacement and exactly three destructions; its audited run reached zero live obligations. `caller_return.clyth` checks caller-owned pointer identity, but its generated program emitted no runtime audit, so do not describe that run as audited zero-live.

### 3. Carry HPACK output backing through the complete helper chain

Trace `h2HpackDecodeHeader` → `h2HpackParseRequest`/`h2HpackParseResponse` → header completion → the retained block/request. Start with source locals `name` and `value`, output `header.name`/`header.value`, parser-local views, and the final block field. Seven of eight timed name/value origins are static, but a static assignment may still replace an earlier dynamic generation that must be released.

The existing import boundary `core/og_region_closure.clyth:499` transports field writes with `value=0`; that is invalidation information, not a backing relation. Add precise parameter/projected-output relations and success-path conditions. Instantiate them for the caller's exact ordinary or managed object. A recursive SCC must converge over finite symbolic summaries; do not repeatedly reconstruct the whole graph or treat a call-site ID as all dynamic activations.

Use an explicit plan containing backing reference, sustaining anchor, valid interval, field generation, call effects, and escape/cleanup obligations. The scratch field guard can cover parser-local views until that field's next replacement. Publish a longer-lived block field before retiring scratch protection. Handle normal return, soft error `-254`, hard/partial failure, eviction and owner replacement separately. A guard somewhere in the graph is not enough: it must dominate the use and survive every intervening effect.

First remove duplicate parser-local acquire/release while keeping a necessary field target query. Next transport backing metadata directly in SSA or an explicit private result ABI so that query disappears too. Do not allocate a sidecar runtime object or use ambient state. A mixed static/dynamic result needs correct old-generation cleanup. Preserve guarded paths for eviction, unknown effects, externally exposed slots and outstanding writes.

**Gate:** the frozen H2 source emits fewer calls in the exact decoder/parser path; dynamic counters confirm the corresponding locks/lookups/guards fell per request; `header_scratch` eviction and all H2 correctness tests pass. If a patch only changes static call-site counts but not executed work, investigate before a throughput run.

### 4. Carry the same proof into Core and native call entries

`lowering/og_lowering.clyth` still rejects a Core body containing a live `Call` in `og_core_native_rejection`; `llvm_lowering.clyth:1046` then uses source lowering. Imported bodies also face admission limits. Do not simply delete those checks.

Add typed borrowed-call/projection operations whose operands include backing and anchor obligations. Resolve effects before admission. A pure/nonescaping callee alone is insufficient if later argument evaluation replaces an earlier argument's backing. Cover argument order, result transport, exceptions, callbacks and recursive forwarding. Native entries should carry ordinary pointers and required cleanup only; general entries keep the guarded ABI when the proof is unavailable. Both paths must consume the same OG plan, never a V3/MECC1 solver or custody-domain merge.

Then extend the validated mechanism to scheduler links and request/response helpers. `h2ScheduleRelocate` is expensive, but changing a link is safe only when independent node owners remain live. Keep guards for eviction and callbacks that close streams. `h2Http2FinalSend` and `h2Http2EmitStream` need a lifetime frontier covering outstanding writes and reentrancy. Do not change H2O algorithms or buffers to make the proof easier.

### 5. Measure, converge, then promote

Use the identical frozen H2 source, current promoted server and pinned C H2O. Compare source LLVM, optimized LLVM and machine code for equivalent hot functions. Existing extracts are under `.build/h2-anchor/`: `h2HpackDecodeHeader-before.ll/.asm`, `h2HpackParseRequest-before.ll/.asm`, and equivalent `h2o_hpack_*‑C.ll/.asm` files. C optimized LLVM came from `.build/h2-parity/c-hpack.ll`; regenerate Clyth optimized LLVM with the same pinned Zig/O2 inputs. Compare dynamic paths, not only whole-function instruction totals or symbol counts.

Keep instrumentation separate from clean timing. Use `.build/h2-output-proof/build_sites.py --base BUILD_LANE --out SITES_LANE` and `.build/h2-transport/count_clear_sites.py` for call-site operation counts. Reuse `og/scripts/benchmark_h2o.py` for six interleaved pairs: 65,536 requests, 4,096 warmup, one connection, pipeline 16, server CPU 2 and client CPU 6. C reference: `.build/v1-integration/h2/upstream-musl/h2o`. No compiler build may compete with timing. Use `.build/h2-transport/measure_counters.py` for a separate PMU run where permitted; preserve its scope and multiplexing checks.

Run all ownership, Core and H2 fixtures, threaded runtime cases, native recursive borrowed-return and copy-rollback gates. Save compiler and server shutdown audits. Use the new candidate through its public CLI to rebuild canonical source, then another matching generation; compare every emitted unit and raw release executable with identical paths/link settings. Require zero-live shutdown for both compiler generations. Promote only after a reproducible throughput/CPU improvement, correct diagnostics/output and convergence. If gain is within run-to-run spread, retain the old production binary and profile again.


## Completed validation for this handoff

With the optimization disabled, `.build/h2-anchor/compiler-gated/program` passed all **42 ownership + 13 Core + 11 H2 focused cases**. Their complete records are `.build/h2-anchor/{ownership,core,h2}/language-validation.json`. The opt-in `anchored_views` case passed separately with zero live entities, regions and guards. These are focused executable/IR tests, not a full network server validation, throughput run, or compiler convergence result.

The gated candidate compiled `raw_slot_write` with its optimization disabled and retained the independent local guard; `raw_slot_write-default.ll/.log` record that check. Neither raw-slot executable was run. With the gate enabled, the saved earlier counterexample still blocks certification.

## Commands and artifact policy

All temporary files and caches stay in project `.build`; never use `/tmp`. Python in `compiler/go/tools/release_build.py` is orchestration, not the Go seed. The compiler named by `--compiler` performs the build.

```bash
# Fresh compiler lane; default is -j4, O2, g0, local Zig and fresh local caches.
PYTHONDONTWRITEBYTECODE=1 python3 compiler/go/tools/release_build.py \
  --compiler dist/clyth/clythc --runtime dist/clyth/libclyth_og.a \
  --lane .build/h2-anchor/NEXT-FRESH-COMPILER

# Experimental focused proof only; keep the gate out of production builds.
work="$PWD/.build/h2-anchor/NEXT-FOCUSED"
mkdir -p "$work/tmp" "$work/zig-local" "$work/zig-global"
env PYTHONDONTWRITEBYTECODE=1 CLYTH_OG_LEXICAL_ANCHORS=1 \
  TMPDIR="$work/tmp" ZIG_LOCAL_CACHE_DIR="$work/zig-local" \
  ZIG_GLOBAL_CACHE_DIR="$work/zig-global" \
  CLYTH_OG_RUNTIME_ARCHIVE="$PWD/dist/clyth/libclyth_og.a" \
  python3 og/scripts/validate_language.py \
  --compiler .build/h2-anchor/compiler-gated/program \
  --zig .build/compiler-support/zig/x86_64-linux/zig-x86_64-linux-0.16.0/zig \
  --work "$work" --manifest og/tests/h2/anchor_cases.json
```

For normal validation, omit the experimental environment variable and use `og/tests/language/cases.json`, `og/tests/core_native/cases.json`, and `og/tests/h2/optimization_cases.json`. Use fresh work lanes. The public compiler's `--core-ir-self-test` is also required. Run that compatibility self-test with `CLYTH_OWNERSHIP_MODE` unset: forcing `og` fails its estate-demand test in both the unchanged promoted compiler and this candidate (exit 234). Both pass with the variable unset. Explicit OG behavior is tested separately by the OG manifests. Evidence: `.build/h2-anchor/self-test-{baseline-og,baseline-default,candidate-default}.log`. Check raw records, not only selection markers.

94 superseded checkpoint/handoff/status notes were removed (523,665 bytes); `.build/h2-next/note-cleanup.json` lists them. Technical specs, proof/reference docs, licenses, frozen library files, machine-readable release manifests needed by restore scripts and raw build/test receipts were retained. Continue updating this one report; do not create another checkpoint Markdown. The user handles tarballs. Remove inactive caches, temporary object trees and superseded experimental binaries after preserving their receipts and required failing IR.

## Historical upstream divergence audit (preserved for separate library work)

The following audit predates the latest compiler promotion; verify each item against the frozen source before a library change. It is not authorization to change the library during this compiler pass.

# H2 source held fixed for the empty-construction compiler experiment

The current experiment changes no H2O library source. `unchanged-h2-source.json` matches every file in the prior promoted source manifest. Both Clyth server variants use that same source and the same Clyth runtime archive. The new throughput delta is therefore a compiler comparison, not a library comparison. The existing 47,492 req/s result includes earlier library tuning; it must not be described as an unmodified line-for-line upstream port.

Upstream reference: H2O commit `8c95f0682c3ff573c8ab6451ed3587b82eb15a4d`, retained at `.build/h2-parity/c-source`.

| Earlier library change | Native Clyth location | Upstream comparison and disposition |
|---|---|---|
| Per-table cache of immutable static HPACK name/value wrapper objects | `module-src/runtime/h2o_clyth/src/hpack.clyth:10`, `:129` | C `lib/http2/hpack.c:373` points directly into the process-global static table. Per-connection lazily allocated wrappers and arrays are a representation/allocation divergence. Flagged; not changed in this compiler experiment. |
| Private inline-send descriptor-array transfer | `module-src/runtime/h2o_clyth/src/response.clyth:101`, `http2_stream.clyth:163` | C `lib/http2/stream.c:367` reserves the stream vector and copies each nonempty descriptor, including inline sends. Clyth's `transfer=true` assigns the private input vector directly. This is a buffer-handling divergence, even though public sends still snapshot and the focused asynchronous-buffer fixtures pass. Flagged for a separate faithful-translation correction. |
| Bypass empty inline response generator | `module-src/runtime/h2o_clyth/src/response.clyth:92` | C `lib/core/request.c:637` installs a static empty generator through `h2o_start_response`, then calls `h2o_send`. Clyth directly updates state and calls final send. This is a control-flow divergence; equivalence for the current fixtures is not a proof of equivalence for all filter/hook behavior. Flagged separately. |
| Reuse stack header scratch and allocate only committed ordinary header wrappers | `module-src/runtime/h2o_clyth/src/hpack_block.clyth:27`, `:68` | C `lib/http2/hpack.c:502` decodes to local name/value outputs, then records accepted headers. This removes a translation-created heap temporary; it is closer to upstream's local decoding, although Clyth still uses heap wrapper objects where C stores header records by value. |
| Encode response header fields without constructing an intermediate parsed-header block | `module-src/runtime/h2o_clyth/src/http2_stream.clyth:123`, `hpack_encode.clyth` | C `lib/http2/hpack.c:1133` flattens request response headers directly. Removing a translation-created intermediate matches that broad data flow. This is not a claim of full byte-for-byte implementation equivalence. |

No new algorithm, buffer policy, vector transfer, cache, or data structure was introduced into H2O in this pass. The first three differences above remain explicitly outside the compiler-only improvement claim. Future library work should restore upstream-shaped representations/control flow rather than add library-specific fast paths.


## Final handoff cleanup

Removed 2091130796 bytes (1.95 GiB) of completed scratch caches, temporary build trees and superseded experimental executables. The removal list is `.build/h2-anchor/scratch-cleanup.json`. Also removed the obsolete November 7 candidate-pointer JSON; the current baseline is pinned at the top of this report. Retained the gated candidate executable, raw test/build receipts, failure IR, source originals and reproduction fixtures. The unvalidated H2 executable and its temporary objects were deleted after confirming byte identity with the preserved baseline. Compiler source still matches `source-gated.json`, H2 still matches all 49 frozen files, and the production compiler/runtime hashes remain unchanged.

Final workspace disk usage: 6.11 GiB (`du -sB1 .`, 6557302784 bytes). Existing pinned toolchains and baseline evidence account for most of the remaining workspace.

## Sol continuation

The mutation repair now records object-scoped effects for pointer stores through dereference and raw indexing. Casts keep the available object identity without asserting a field offset. Address exposure uses the same recorder. A missing object or actual-argument mapping produces an explicit plan-wide invalidation that reaches callers. The augmented production fixture checks direct stores, indexing, helper writes through erased pointers and aliased arguments, and a pointer-to-integer round trip with no exact mapping. The prior experimental compiler incorrectly admitted the first three additions. The repaired compiler preserves the necessary guards and still admits the stable controls. See `.build/og-mutation/{before,after}.log` and `.build/og-backing/replay-focused/language-validation.json`.

The lexical backing check now records the declaration and scope of ordinary local addresses through casts, projections and local aliases. The three saved escape examples fail with the expected diagnostic and zero-live compiler shutdown. The caller-owned pointer return and native recursive-return IR controls pass. An earlier version rejected bounded member borrows and the self-hosted compiler's temporary call-state stack. The current diagnostic covers returns, direct slot writes, and direct publication into pointer fields on caller parameters or globals. Nested destinations, field loads, returned aliases from calls, and storage generations still need explicit ownership and cleanup facts. This is a focused safety repair rather than a complete escape analysis.

The current candidate passed 42 ownership, 13 Core and 11 H2 executable cases, three diagnostic cases, the experimental anchor fixture, and the default Core IR self-test. Full builds used `dist/clyth/clythc`, then `.build/og-backing/compiler-replay/program`, then `.build/og-backing/self-replay/program`. The last two generations matched across all 114 LLVM units and the release executable, SHA256 `40b5bee1b4df8e69bcbc06fcf8a7119682ee5f45fa10287269746ee662192c25`. All three compiler builds reported zero live obligations. The candidate server passed the full loopback protocol gate and zero-live shutdown. Its replay matched the same server binary and 37 LLVM units. The promoted compiler and server remain the baseline.

The correctness candidate still performs more runtime work. With the same 4,096-request counting workload, whole-request locks rose from 569.68 to 584.41, lookups from 1,628.60 to 1,715.71, and guards from 168.62 to 178.14. The first mutation implementation also invalidated scalar writes through byte pointers. Narrowing it to pointer-slot writes restored decoder counts to 36 locks and 111 lookups per request. Request-parser counts still rose from 27 to 29 locks and 77 to 89 lookups. This is consistent with unmapped output effects invalidating entry anchor proofs. Compare `.build/og-backing/trace/executed-delta.json` and the raw/O2 LLVM and object disassembly in that directory against the C extracts in `.build/h2-transport/before`.

The current HPACK blocker is visible in `.build/og-backing/trace/hpack-region-facts.json`. The decoder emits name/value field writes on formal object -306 in the captured root plan. The parser has write facts for its retained header allocations, but its ordinary scratch alias has no object binding to receive the decoder's writes. Carry that ordinary object identity through the call and represent successful and partial output generations before attempting guard removal. This should narrow invalidation to scratch and its dependent views, then let the parser consume an explicit backing relation until the next decoder iteration. Core and lowering still lack that complete contract. The experimental certificate remains opt-in.

Six interleaved matched trials confirmed a throughput regression for the correctness candidate. The median was 53,305 req/s versus 55,269 for the promoted Clyth server and 359,479 for C H2O. The candidate median p99 was 368.07 µs versus 352.23 µs, and process CPU per request was 18.63 µs versus 17.99 µs. All three correctness lanes passed. The measured regression blocks promotion. See `.build/og-backing/paired/h2o-pair.json`.

Removed 1.36 GiB of inactive output and caches. Workspace usage is 6.68 GiB. The current source manifest, pinned inputs, final binaries and verification receipts remain available.

## Scratch record effect binding

Ordinary typed record addresses now have declaration-scoped effect identities. Call extraction snapshots the lexical actual at its argument evaluation point. Effect substitution binds the callee's formal writes to that identity without adding an estate class or ABI operand. Reads through a whole-record alias and reads directly from the record use the same identity. Casts that change the pointer representation and projected addresses keep the escape origin but cannot supply a whole-object effect binding. Runtime generation and cleanup are still distinct from this declaration template.

The direct, aliased and recursive output fixture has three distinct lexical objects with writes for both fields and no estate classes for those objects. The linked fixture passed identity and replacement checks, destroyed all three entities exactly once and shut down with zero live obligations. The final compiler also passed 42 ownership, 13 Core and 11 H2 fixtures, three diagnostic cases, the opt-in anchor fixture, Core IR self-test and native recursive return IR gate. See `.build/og-scratch/assert-facts.py`, `final.log`, `transport-run.log` and `regress.log`.

Both frozen H2 builds emitted identical LLVM across all 37 units and an identical executable. The full loopback protocol check passed with zero live obligations. Relative to the prior correctness candidate, measured locks fell from 584.41 to 576.68 per request, lookups from 1,715.71 to 1,674.40, and guards from 178.14 to 176.22. The request parser returned to 27 locks and 77 lookups. Decode fell to 32 locks and 87 lookups. The promoted server still executes fewer whole-request operations. See `.build/og-scratch/counts/results.json` and `trace/`.

The remaining boundary is the output value and its lifetime across CFG edges. Imported writes still carry an unknown value and a call-site generation template. That information can invalidate earlier reads but cannot prove that a successful decoder result anchors the next parser reads, or specify how a partial failure changes the slot. The next implementation must carry the value alternatives and cleanup obligation across successful, soft-error and failure exits, then consume the resulting proof in lowering. The anchor experiment stays opt-in.

Full builds were launched by `dist/clyth/clythc`, then `.build/og-scratch/compiler-final/program`, then `.build/og-scratch/self/program`. The last two generations matched all 114 LLVM units and the release executable, SHA256 `60cf66a2b718def4db7a502d17a88e5e783071a11fb1be31d48762835d8abf86`. All reported zero live obligations.

Six matched trials gave medians of 55,085 req/s for the scratch candidate, 55,789 for promoted Clyth and 358,261 for C H2O. Candidate p99 was 326.61 µs and CPU/request was 18.05 µs versus 320.25 µs and 17.81 µs for promoted Clyth. The throughput ranges did not overlap. The candidate remains unpromoted. See `.build/og-scratch/paired/h2o-pair.json`.

Final cleanup removed 0.98 GiB of inactive caches and objects. Workspace usage is 6.90 GiB.

## HPACK output transport and mutable local metadata

The decoder and both parsers now share an exact private-output plan. Semantic analysis indexes declaration uses and direct block positions. OG admits a scratch record when its address has one alias, the sole writer is a directly resolved call, and the writer uses the formal only as a field base. A hidden decoder entry commits the same target to an ordinary caller stack cell after the real field publication. Partial writes leave the other cell untouched. The parser reuses that target for its lexical views and later reads in the same generation. The scratch field keeps its guard, and publication into retained headers still acquires independent protection before the next write.

The decoder also carries mutable private local targets in native companions. The committed root store updates the companion, and reads through branch joins use that value. The real root and cleanup remain in place across eviction and replacement. Address exposure and captures keep the general path. This is separate from the experimental lexical-anchor gate, which remained disabled.

| Executed operations per request | Promoted | Scratch candidate | Output transport | Output transport and local companions |
|---|---:|---:|---:|---:|
| Whole-server locks | 569.68 | 576.68 | 556.31 | 538.43 |
| Whole-server lookups | 1628.60 | 1674.40 | 1617.43 | 1599.82 |
| Whole-server guards created | 168.62 | 176.22 | 175.10 | 175.17 |
| Request-parser locks | 27 | 27 | 7 | 7 |
| Decoder locks | 36 | 32 | 32 | 24 |

These are instrumented operation counts with startup and teardown subtracted, using the saved 4,096-request workload. No throughput run. Both parsers emit zero `clyth_estate_target` calls, down from five and four in the promoted LLVM. The decoder’s output entry has two remaining lookup sites and executes neither on this workload. Before/after LLVM, optimized LLVM and object disassembly are in `.build/og-private-slots/trace/`. The upstream reference is `.build/h2-transport/before/c-hpack-release.ll`, where the decoder writes plain pointer outputs.

Both new production fixtures passed. They cover partial output, replacement, independent publication, address exposure, helper-mediated writes, exception cleanup, joins, and exactly-once destruction. The compiler passed 42 ownership, 13 Core, 13 H2 and three diagnostic fixtures, including the threaded cases, plus Core IR self-test, the native recursive borrowed-return IR gate and three copy rollback/old-generation checks. The frozen H2 server passed the full loopback protocol check with zero live entities, regions and guards. All 49 H2 source hashes matched the frozen manifest. Raw results are under `.build/og-private-slots/`.

Of the decoder’s remaining 24 locks per request, seven are static-table assignments into its private roots, eight publish the two output fields, four clear decoder roots, and five come from decoded-string allocation/result transport. The next decoder change should prove which private roots have no old dynamic target and which result paths are statically null. Use that proof across publication and cleanup so an empty generation never enters the runtime. Any dynamic predecessor, eviction, or retained publication still needs the appropriate transition. Separately, the current whole-server counts put `h2ScheduleRelocate` at 32 locks per request, ahead of the decoder at 24. Trace its repeated work before choosing between the next HPACK change and the scheduler path.

The final canonical `-j4` builds were launched by `dist/clyth/clythc`, then `.build/og-private-slots/compiler/program`, then `.build/og-private-slots/self/program`. All linked against the pinned Clyth runtime and exited with zero live obligations. The final two generations matched all 115 LLVM units and the release binary byte for byte. See `.build/og-private-slots/convergence.json` for link and exit records. The promoted executable remains the throughput baseline.

Cleanup removed 3.59 GiB of inactive Zig caches, generated build trees, instrumentation objects, and superseded binaries. Workspace usage after cleanup was 7.34 GiB. See `.build/og-private-slots/cleanup.json`.

## Scheduler relocation lock attribution

On the matched 4,096-request counter workload, `h2ScheduleRelocate` went from 32 to 24 lock acquisitions per request. Whole-server locks went from 538.43 to 519.52. Relocation still does 76 metadata lookups and creates about 5.94 guards per request. The change fuses observation and publication under one existing runtime lock for standalone field-to-field assignments whose destination resolves without calls, indexing, casts, or other effects. The original observation remains when destination evaluation can mutate the source field. The focused `field_transport` fixture checks both paths and exactly-once destruction. The frozen H2 server passed full protocol and zero-live shutdown tests. No throughput run or promotion.

The pinned C implementation updates its intrusive lists directly and frees or transfers the source queue. Its relocation has no metadata locks. The native Clyth translation moves between an embedded stream scheduler and a recent-priority node. The live connection, stream, recent-node ring, and queue/list storage must supply the lifetime anchors before links can lower as plain pointers. The next proof must cover parent and sibling backlinks, source detachment before stream retirement, recent-node reuse, active children and queue transfer, and any reference that leaves the connection. Thread confinement by itself would still leave a lifetime problem if any backing can retire while linked.

The remaining 24 acquisitions are eight fused field publications, thirteen binds/clears, two destination-owner observations, and one parameter-root cleanup. Among them are clears of detached source links and transfers of fields that often carry null in the measured workload. Those counts do not prove the corresponding slots are always empty. A useful next fixture should relocate a live child and queue, retire the source, and retain the destination. Pair it with variants that replace live backing or publish across a thread so the compiler rejects native-link lowering when the anchor cannot be proved.

Source comparison, LLVM, operation counters, and validation logs are under `.build/og-scheduler/`. All 49 H2 sources match their frozen hashes.

The active-child scheduler fixture also passed with 133 entities created and destroyed and zero live obligations. The public `-j4` self-rebuilds launched by `.build/og-scheduler/verified/program` and `.build/og-scheduler/self/program` matched all 115 LLVM units and the release executable. Both exited with zero live obligations. Cleanup freed 2.08 GiB. Workspace usage is 7.91 GiB.

## Astra: proof contract for native scheduler links

Source review on 2026-11-13. All 49 frozen H2 files were rehashed and matched. This section is a proposed compiler proof and its implementation boundary, not an implemented certificate or a new benchmark. The current measured relocation result remains **24 locks/request**, following the earlier 32. No compiler, runtime or library source was changed for this review.

### The sufficient proof

Prove **inductive validity of non-owning intrusive links, with unique ownership of queue storage and explicit detach-before-retire obligations**. A connection that is merely alive is not sufficient. A live connection can remove a stream, close a queue, or reuse a recent node. The proof must exclude those particular retirement/replacement events while the affected borrows remain usable.

Let `O` be the unique cleanup-owner relation and `B` the intrusive borrow-edge relation. `O` must be acyclic and single-owner. `B` may contain parent/child and forward/backward cycles. A cycle in `B` does not require promotion, runtime guard registration, or merging the owners' lifetime regions. For every usable edge `e = slot -> backing`, prove:

```
uses(e) are contained in live(backing, allocation_generation)
retire(backing) follows detach(e) and the last use of every alias derived from e
one cleanup obligation exists for backing until transfer or destruction
```

This is a temporal property, not the stronger and usually false claim that the target outlives the containing object. The edge may be detached while both objects remain alive. A dead slot can retain pointer bits only if no later path observes them before reinitialization; do not confuse that with a live borrow.

Use a compile-time shape predicate `Scheduler(C, topology, owner_obligations, versions)`. It describes a well-formed dependency tree, its intrusive scheduling queues, exact embedded backing, and the permitted lifecycle transitions. `C` names a connection's proof domain; it is **not** an Estate, a merged lifetime, a new runtime arena, or permission to postpone every stream's destruction until connection close. The predicate must establish, rather than assume, the following facts:

| Storage or edge | Required ownership/lifetime fact |
|---|---|
| `connection.scheduler` | Embedded projection of this exact live connection activation. |
| `stream.scheduler` | Embedded projection of this exact stream allocation, with its current owner/anchor retained until scheduler detachment and all remaining stream uses. Membership in `streams` alone does not establish which slot is the owner. |
| `connection.recent[i]` | Exact selected element and backing; replacement/reuse effects are tracked. On first insertion, the destination is sustained by local `saved` **before** publication to the ring. |
| `node.queue` | One queue cleanup obligation, including the array and all list backing. It can transfer to another node or be discharged. Tree and queue backlinks never acquire that ownership. |
| `parent`, children, siblings, queue list/backlinks | Non-owning links justified by the structural invariant and detach-before-retire. Their stores change topology and memory versions, not ownership of the target. |
| Locals and externally retained aliases | Separate use intervals. An alias retained by a callback, another thread, an outstanding write, or generic code must be covered independently. It cannot be silently included in the closed scheduler predicate. |

Source anchors are `module-src/runtime/h2o_clyth/src/http2_connection.clyth:143` (allocation and map/list insertion), `:106` (stream close), `:122` (connection close), and `module-src/runtime/h2o_clyth/src/http2_priority.clyth:17` (recent-node reuse and relocation). These establish the candidate lifecycle ordering. They do **not** establish closed-world alias coverage or current OG owner selection by themselves.

### Relocation proof, following the actual source

The proposed Hoare contract is:

```
{ Scheduler(C, T, O, V)
  and source is an open non-root node in T
  and destination is distinct, detached, and has no undisposed queue owner
  and source, destination and affected neighbors have live backing
  and this mutation has exclusive access to the affected footprint
  and no unaccounted escape, callback, retirement or exceptional observer }
relocate(destination, source)
{ Scheduler(C, substitute(T, source, destination), O', V')
  and source has no incoming usable scheduler edge
  and source has no queue cleanup obligation
  and queue identity and all surviving node identities are preserved }
```

`substitute` replaces the node's position in the tree and its membership in its parent's scheduling queue; it does not merge allocations or transfer ownership of child streams. The identity of `destination` stays distinct from the source stream backing. All live borrows outside the scheduler footprint remain explicit obligations in the caller's frame.

Hand-check of `http2_scheduler.clyth:98` through `:112` under those preconditions:

1. **Destination initialization, lines 99–100.** Parent/children are borrowed links. Prove the destination is fresh or was completely detached by `h2ScheduleClose`; `opened == false` by itself is not a proof of empty cleanup state. The fresh destination's local owner bridges the interval until `recent[index] = saved` at `http2_priority.clyth:19`.
2. **Children and queue, lines 101–102.** For the child loop, maintain a processed prefix whose parent is destination and an unprocessed suffix whose parent is source. Both nodes and all children remain live throughout. `child.next` is unchanged; a finite acyclic sibling list supplies termination. If there are children, move the **single** queue cleanup obligation to destination while preserving the same queue, array, and list allocations. The source null store then cannot destroy the moved queue. The temporary two physical pointer copies do not represent two owners. If there are no children, prove no queue-list borrow remains and destroy the old queue once, including its owned array/lists. Never replace that branch with a leak or unconditional transfer.
3. **Tree replacement, lines 103–106.** The parent head/tail or preceding/following sibling are the exhaustive incoming positions in a valid sibling chain. Redirect each to destination and clear the source links. Alias cases such as a singleton list must satisfy the same invariant; arbitrary source/destination aliasing must be rejected.
4. **Parent queue replacement, lines 107–111.** `source.queueList` belongs to the **parent's** queue, not the queue transferred in step 2. Rewire its head/tail or neighboring queue nodes to destination. The parent's queue owner stays live throughout. This distinction is necessary to prevent proving the wrong backing live.
5. **Detachment, line 112.** Clear the remaining source queue/parent links and mark it closed. The well-formed graph predicate now proves no usable scheduler edge targets `&stream.scheduler`. It does not prove the entire stream has no other borrowers. `scheduler.owner`, proceed/pending queues, request references, and any callback aliases have separate obligations.
6. **Caller continuation.** `http2_priority.clyth:19` deactivates the destination and publishes it to the recent ring. `http2_connection.clyth:109` calls preservation before map removal at `:110` and active-list unlink at `:111`. The source stream may retire only after its remaining nonscheduler obligations finish. In the response-priority path (`http2_priority.clyth:27`), the same embedded source node is reopened rather than destroyed; invalidate its old topology refinements before the new open operation.

The proof is inductive over operations, not over a fixed number of runtime nodes. Constructor/open establishes the predicate. Append/unlink, queue set/unset/pop, rebind, close and relocate preserve it. Connection shutdown discharges it. Each list loop uses an inductive prefix/suffix invariant; recursive rebind/increment/decrement requires the tree invariant and a decreasing ancestor/child measure. Compile-time checking must summarize those schemas, not enumerate or rescan every runtime node.

For recent-node reuse, distinguish **allocation generation** from **topology incarnation**. Closing and reopening an existing ring node can preserve its pointer and allocation while invalidating its old parent/child/queue facts. A pointer to that still-live allocation is not automatically dangling, but an old shape certificate is stale. Reuse, joins, raw writes and unknown effects must invalidate the relevant certificate versions.

### Why this can eliminate the complete sequence

Once the above facts are verified, link reads and stores require only ordinary pointers. They need no per-edge target lookup, borrow registration, slot clear in the OG table, or parameter guard whose only purpose was that closed topology operation. Queue transfer becomes an ownership-plan move and ordinary stores; leaf-queue cleanup becomes native exactly-once cleanup. Those operations introduce no new runtime reference counts, membership checks or graph scans.

This cannot be implemented by skipping `og_bind_borrow` in relocation alone. The existing runtime may still regard a queue as owned by source, or other code may query metadata for a link now written without registration. Such mixed lowering could free the transferred queue or lose a backing identity. The certified field family must have consistent producers, consumers, owner selection, and destructors. A boundary to generic code needs an explicit valid transport plan or must keep the guarded representation. Null custody is not a certificate.

An outer dynamic owner may still protect a connection or stream for unrelated reasons. Reusing an already-established sufficient owner removes scheduler-local guards; it does not prove zero runtime locks across the whole server. Likewise, native allocation/free can have allocator-internal synchronization. The acceptance target here is **zero OG metadata/guard locks in certified scheduler operations**, not a claim that the process never executes a lock instruction.

### Exact compiler work for Sol

1. **Introduce an authoritative verified link/owner plan.** Extend the ownership-bearing Core representation with exact embedded backing, linear cleanup transfers, non-owning link writes, memory versions, and detach/retire effects. A proposed record is `NativeLinkPlan { footprint, backing_origins, owner_tokens, edge_roles, generations, entry_preconditions, exit_postconditions, exceptional_edges, effect_revision }`. It has no runtime payload. Infer and check roles from stores, calls and destruction across the closed lifecycle; do not authorize by H2 function names, a type whitelist or an unchecked user assertion.
2. **Extract and verify the lifecycle slice together.** Cover scheduler construction, queue helpers, tree mutation, relocation, close/dispose, and the caller insertion/removal boundaries. Use symbolic container-element identities and substitution of actual arguments; do not equate different `recent[i]`, connections, or allocation activations. Unknown writes/escapes block admission. The finite summary lattice is over field roles, effects and typestates; unbounded runtime populations are represented by inductive predicates. Recursive dependency worklists revisit only changed summaries, and budget exhaustion remains an explicit rejection.
3. **Require complete normal and exceptional effects.** The straight-line source has no explicit callback in relocation, but implicit cleanup, null/bounds failure and destructors still count. `og/runtime/dynamic_runtime.clyth:503` invokes destructors outside the runtime mutex. Prove the certified native cleanup cannot reenter or throw, or provide cleanup edges that maintain a valid state. Never remove that risk by assuming the current mutex makes a multi-store operation atomic.
4. **Use a private verified entry and migrate its entire field/cleanup path.** Consume the same plan in parameter binding, loads/stores, ownership transfer and destruction. The relevant current seams are `lowering/og_lowering.clyth:142` (entry guards), `:177` (assignment transport), and `lowering/llvm_ownership.clyth:627` (metadata observation). Keep the general ABI when the caller cannot establish the precondition. Field-version joins and ownership moves must survive both Core and source lowering; an incomplete Core body must not regain admission by deleting rejection checks.
5. **Do not stretch the present lexical proof.** `core/og_source.clyth:667` rejects publication/unclosed parameter effects. Scheduler publication is legitimate only after the structural lifetime proof above. `core/og_owned_source.clyth:120` handles a restricted lexical group and rejects branch mutations; it cannot express this cross-call, loop-carried topology. Replace/extend that ownership subsystem with the verified lifecycle contract rather than weakening its checks. `core/core_state_ownership.clyth:1` explicitly says its verifier has no production extractor; its self-tests alone cannot authorize native lowering.
6. **Keep the callback boundary explicit.** `http2_scheduler.clyth:123` calls a callback and then uses node/ref again. `http2_stream.clyth:191` can invoke a pull callback. Prove the actual callbacks preserve the required anchors or keep protection around that interval. Unknown callback aliases and cross-thread publication remain guarded. The `connection.emitting` flag is not by itself a concurrency or no-retirement proof. An ownership transfer between threads can be valid, but needs its own synchronization and exclusive-access proof.

The smallest complete useful slice is the intrusive scheduler lifecycle plus its queue ownership and caller retirement boundaries. Replacing scalar/CFG machinery is not required to represent this proof. A body-local stable-pointer flag or eliminating only one more metadata query will not establish it.

### Executable acceptance cases before admission

The existing `og/tests/h2/scheduler_relocation.clyth:3` exercises a live child/queue, source scope exit, subsequent use and teardown. Its recorded dynamic zero-live pass is a seed fixture, not evidence that a new native proof works. Extend production-entry coverage with:

| Case | Required result |
|---|---|
| Empty source with no queue; empty source with a previously allocated empty queue | No ownership fabricated; leaf queue and all its lists destroyed exactly once. |
| Active children, multiple siblings, source first/middle/last, singleton queues | Backlinks and head/tail remain valid, queue pointer unchanged, source can retire without destroying the transferred queue. |
| Distinct source/destination; source equals destination; destination still open | Valid case admits; invalid preconditions retain guarded handling or diagnose. Never certify the same node as two independent owners. |
| More than ten preservation operations, ring wrap and old-node close/reuse | Exact backing remains correct; old topology versions cannot be reused. Include an old recent node that is an ancestor of the source before close. |
| Source reopen via response priority; two independent connections | Reopen creates new topology facts; connections retain separate identity and cleanup. |
| Last-use witness after source retirement; target replaced or retired too early | Positive case executes correctly; negative case cannot receive a native certificate and retains a real lifetime obligation or diagnoses. |
| Parent queue destroyed while a node remains enqueued | Reject native proof even though the connection itself is still live. This is the direct counterexample to the original broad anchor claim. |
| Helper-mediated raw write, erased cast, escaped alias, callback retirement, cross-thread publication | Unknown/uncovered effects invalidate the proof. Include positive closed-helper controls so unknown handling does not disable all useful cases. |
| Exceptional exit during construction/close, cancellation, pending/proceed and outstanding-write references | Exactly-once cleanup on every exit; scheduler detachment does not erase nonscheduler borrows. |
| Native and generic entries used in one program | No missing metadata queries or inconsistent destructor ownership across representations. |

For the admitted slice, verify emitted LLVM has no `clyth_estate_target`, `clyth_estate_copy`, `og_bind_borrow`, root clear or indirect OG cleanup sequence attributable to certified links, including nested generated destructors. Verify queue moves preserve allocation identity and cleanup counts. Then run operation counters on the frozen H2 server and require the attributable 24 relocation locks to reach zero (or report exactly which unsatisfied obligation remains). Protocol/ownership/threaded checks, zero-live audits and matching public self-rebuilds still precede promotion. This review did not run new compiler tests or claim admission.

### Separate upstream representation finding

The pinned upstream `.build/og-scheduler/upstream-scheduler.c:26` stores 64 anchors plus one special anchor **inline in the queue allocation**. The frozen Clyth `http2_scheduler.clyth:5` through `:9` stores an array of pointers and constructs **65 separate `H2ScheduleList` allocations**. This is an observable representation/allocation divergence, not a compiler lock-removal result. The proof above deliberately covers those separate backings. Leave the library frozen for the compiler comparison; evaluate restoration of upstream's embedded layout as a separate, explicitly measured translation correction. Do not count that prospective gain as a compiler improvement.


## Qwen onboarding and latest native-link status — 2026-11-14

The requested project-wide onboarding document is [QWEN-HANDOFF.md](QWEN-HANDOFF.md). It contains verified artifact identities, source layout and terminology, explicit stage-0/self-hosted release commands, correctness and H2 measurement workflows, documentation integration, cleanup policy, and the next complete scheduler proof. No compiler or H2 source was changed during this documentation pass.

Latest native-link candidate: `.build/og-native-links/verified-compiler/program`, SHA256 `123907af584ac16e3377f877bd8e65c46b6f98b13096958e1aadb966efc36397`. It was launched by `.build/og-native-links/branch-compiler/program` and exited in 83.225 seconds with zero live OG obligations. It is not promoted.

The current `owned_queue_relocation.clyth` source SHA is `d4b95ffa7aed992a824cb1e6426d04e6691c434781517da516998d711160db40`. `.build/og-native-links/final-fixtures/language-validation.json` matches that source and records both transfer/exception and live-source-negative cases passing, with zero live OG obligations. The older `verified-fixtures` failure belongs to source SHA `df590506ac620b89c89732e0e055826ad0f5bad267a6cc0104bb7c260762dc03`; retain it as historical first-failure evidence.

**Current blocker:** `.build/og-native-links/final-native/native-allocation-validation.json` records 51 allocations, 43 frees, eight live native allocations (584 bytes), despite zero OG live obligations. Attribute the allocations and teardown/audit ordering before claiming complete cleanup. Earlier smaller native-allocation passes do not certify this expanded case. The prior compiler and candidate also share the `function_initializer_fallback` manifest assertion failure; investigate it separately.

The latest full H2 server, launched by the candidate above, completed in 15.817 seconds with zero-live compiler shutdown. All 37 LLVM units and executable match `.build/og-scheduler/server-verified` exactly; server SHA256 is `0fcd7262975072640c15a253e9c314a88f167f2954b2711341c9446d05e1e61e`. No additional throughput gain is claimed or benchmark justified. All 49 frozen H2 files were rehashed and matched during handoff preparation. The inductive child-loop/recent-node/caller-retirement certificate remains the production admission boundary.

No new full candidate convergence or complete regression pass was performed for this document. The promoted compiler/runtime remain untouched. Current workspace allocated size before the handoff write was 10,769,588,224 bytes (~10.03 GiB), of which ~9.97 GiB was `.build`; no artifacts were removed this pass.

## Resumed Qwen diagnostic pass — 2026-11-14

Allocation attribution is complete; **no allocations were suppressed and the runtime archive was not changed**. Evidence and exact input hashes are in `.build/og-allocation-attribution/diagnosis.json`. The reusable `validate_native_allocations.py --trace-allocations` option now emits symbolized per-allocation records, checks their count/bytes against the original audit, and retains the zero-live acceptance rule. It extends a local copy of the pinned audit control, whose SHA remains `e07ea87689547410ef908505245d0e7dd936e52790f136e2ae532b901fae6dad`. The harness also rejects a runtime archive whose hash differs from the fixture's recorded archive and fails an empty selection. Both negative checks were exercised.

All eight outstanding allocations originate in `og_dynamic_initialize`: 64-byte mutex storage, 64-byte condition storage, the 208-byte state record, four 56-byte index records, and the 24-byte cleanup-queue record. They total 584 bytes. The generated initializer disassembly and `.fini_array` evidence are retained. The allocation reporter is the only `.fini_array` entry in the isolated executable and runs after the OG `atexit` report. This is actual unreclaimed process-lifetime control storage, not a delayed queue cleanup, an exception packet leak, or an omitted singleton allocation in the old site histogram.

| Matched control | Prior scheduler compiler | Current native-link compiler |
|---|---|---|
| One caught exception | 23 allocations / 15 frees; eight live, 584 bytes; zero OG obligations | Identical |
| 1,000 caught exceptions | 11,012 / 11,004; eight live, 584 bytes; zero OG obligations | Identical |
| Transfer, leaf disposal, and child queue transfer without exception | 119 / 53; 66 native allocations / 4,928 bytes and three OG entities/regions/guards remain | 21 / 21; zero native allocations/bytes; no dynamic OG runtime needed |

Launchers were `.build/og-scheduler/self/program` and `.build/og-native-links/verified-compiler/program`; archive `dist/clyth/libclyth_og.a` stayed pinned. The original expanded fixture was re-audited with the new tracer and still records 51 / 43, eight live / 584 bytes, zero OG obligations. See `original-trace/native-allocation-validation.json`. Do not call its strict native-balance gate PASS. Reclaiming runtime controls requires a separate safe process-lifecycle/static-storage design; freeing them inside the existing audit callback would not prove safety for late callbacks or workers. No compiler/runtime source change or promotion was performed in this diagnostic pass.

Qwen's saved suites show 42 ownership, 13 Core and 16 H2 cases passing. Its direct recursive-return checker failed because `ladder.sh` omitted `CLYTH_OWNERSHIP_MODE=og` for that standalone invocation. Recompiling with explicit OG mode passes the native recursive-return checker (`recursive-og.ll`, `recursive-check.log`). This was a mode-selection error, not evidence of a new OG ABI regression.

The old `function_initializer_fallback` fixture was pure and already lowered natively, so its demand for dynamic work was stale. It now has an observable factory side effect and validates that the factory runs once and preserves scalar/string results through guarded lowering. A separate `function_initializer_native` fixture retains the pure native case with native allocation-balance validation. Both emitted paths are asserted; no safety check was simply removed. Full static-cleanup suite: **26/26 PASS**. Pure factory native audit: **0 allocations / 0 frees** after optimization. Receipts: `.build/og-allocation-attribution/static-cleanup/` and `factory-native-final/`.

Next production proof remains the inductive scheduler lifecycle from the section above. The current native-link extension handles the reduced transfer, while the frozen full H2 server has no new output change from it. No throughput or full compiler rebuild was run for this diagnostic/test correction. Only this pass's completed Zig caches were removed; exact paths and bytes are in `.build/og-allocation-attribution/cleanup.json`. All failure records, binaries, source/IR/object inputs and pinned references remain.

## Source-only compiler pass — 2026-11-14 (not built or tested)

At the user's request, this pass performed source analysis and edits only. **No compiler, fixture, benchmark, or self-rebuild was executed.** Existing binaries do not contain these changes, and prior test receipts must not be attached to this source revision. The promoted compiler and runtime archive are unchanged. All 49 frozen H2 file hashes still match.

### Source changes now present

- **Call-occurrence ownership facts:** `core/og_owned_source.clyth` now gives each checked helper call its own `OGOwnedHelper` frame containing field-store, expression, branch-selection and nested-call facts. Previously the plan keyed all facts by the shared callee AST and rejected a second call to that helper. Separate frames preserve exact actual backings and slot generations across repeated/nested helper occurrences. All actuals resolve before binding formals; bindings, caller block, direct-store context and active-call state are restored after replay. Recursive cycles, depth/budget exhaustion, unknown callbacks and unsupported writes remain rejected.
- **Lowering consumes the same call frame:** `lowering/og_lowering.clyth`, `llvm_lowering.clyth` and `llvm_ownership.clyth` track and restore the matching frame. Nested lowering cannot use another invocation's branch or cleanup schedule. Pointer reads, stores and retirement resolve through the current frame. Explicit proven-null field facts are distinct from missing provenance and can avoid redundant target transport without guessing from null custody.
- **Copy/clear interval recognition:** a backward next-write index pairs an exact source-slot copy with its next clear only while the destination is unchanged. Unrelated topology clears can occur between them. Both endpoints must belong to the same verified call occurrence. The existing generation replay still checks the actual owner, ancestor cycles, retired nodes and last uses before committing any graph facts.
- **Cleanup plan consumption:** selected owner children are indexed once in stable allocation order. Native cleanup visits that adjacency instead of rescanning every node recursively. Ordinary replacement stores carry a checked `retire_root`, so lowering no longer reconstructs cleanup authority by scanning all prior stores. Transfer cases retain their per-store retirement schedules.
- **Retained-state verification:** `core/core_state_ownership.clyth` now uses stable outgoing-edge adjacency and flat predecessor arcs. Discharge reachability propagates through a reverse work queue; each state changes false -> true once. This replaces repeated whole-state/whole-edge sweeps and reconstructing transitions in every round. Source-order validation and final diagnostic selection are preserved by construction. This is a source-level complexity argument, not measured compiler speedup.

Expanded helper/nested-call/scalar-state/transfer-interval admission is **disabled by default**, behind `CLYTH_OG_CALL_FRAMES=1`, snapshotted once per plan. Frame representation and cleanup/verifier implementation changes still require default-mode regression validation. Do not call the whole patch tested merely because new admission is gated.

### Fixtures written, not executed

`og/static-cleanup/tests/call-frame-cases.json` is a separate opt-in manifest for:

1. `owned_helper_occurrences`: same helper with distinct actuals and opposite branch outcomes; independent source retirement and scalar state preservation.
2. `owned_helper_chain`: two transfers through repeated nested helper ASTs; queue identity retained through both source retirements.
3. `owned_transfer_interval`: unrelated child/sibling clears between queue copy and source clear.
4. `owned_helper_unknown_effect`: callback replacement must retain guarded handling and the old-generation backing.
5. `owned_transfer_interference`: destination overwrite invalidates the proposed copy/clear transfer; the retained alias must remain valid.

The native positive cases require no ownership calls in `work`, no remaining helper calls, and native allocation balance. Negative cases require their guarded call paths. `core_state_ownership_test.clyth` adds a long pending chain, a non-discharging tail SCC, and source-order diagnostic checks. Their expected outcomes remain unverified until compilation/testing is authorized.

### What this does not establish

This does **not** certify the full dynamic H2 scheduler: symbolic child-loop invariants, exact embedded stream backing, indexed recent-ring generations, callback/IO lifetime frontiers and cross-thread escape are still needed. The bounded exact-allocation helper proof must not be widened by assuming arbitrary nodes share a connection lifetime. No H2 runtime operation or lock reduction is claimed from these unbuilt edits. The 584-byte process-lifetime runtime-control allocation remains unchanged; reclaiming it in the audit callback was not introduced.

When compilation is authorized again, materialize a fresh candidate from the preserved self-hosted compiler, validate the default-mode static/ownership/Core suite, then run the opt-in call-frame manifest and native allocation audits. Check rollback/rejection and old-generation protection before considering broader admission. Full H2 IR/counter comparison and self-rebuild convergence follow only after these gates. Until then, continue source review rather than starting a build automatically.


## Visual compiler guide and build-tool consolidation — 2026-11-14

The copied website's `#/docs/core-ir` route now hosts an offline React explorer:
eight pipeline boundaries, 93 source files with generated declaration line anchors,
Core/OG data records, the actual 25-pass schedule with implementation-file links,
and recipes for extending passes, syntax, backing proofs and retained lifecycles.
It explicitly describes per-function Core admission/source fallback, compatibility
machinery, the unintegrated retained-state extractor boundary and unbuilt edits.
`tools/compiler_map.py` in the docs site regenerates the map; `--check` detects drift.
No npm dependencies or compiler artifacts are needed to render the website.
Browser checks passed for page rendering, phase navigation, declaration search and
pass-to-source selection; the final page produced no browser errors. Preview:
`.build/docs-tooling/core-map-preview.jpg`.

The recommended chain is now `scripts/build-selfhosted.sh --work .build/NAME -j4`.
It uses the promoted self-hosted compiler by default, then its output through the
public CLI, records source/toolchain/runtime pins and actual link logs, requires
nonempty zero-live compiler audits and compares exact LLVM/release executables.
`--bootstrap` is an explicit existing-Go-translation recovery chain; it does not
regenerate Go. Runtime rebuilding remains a separate provenance boundary with a
pinned archive input to each compared generation. Nothing promotes automatically.

`compiler/go/tools/release_build.py` and `compare_builds.py` are now compatibility
shims to `scripts/compiler/`; release wrappers moved out of disposable `.build`
state into `scripts/`. The default runtime is the promoted archive, affinity comes
from available CPUs, full compiler jobs must be at least four, and inherited
compiler experiment variables are cleared. The old aggregate distribution scripts
remain for packaging compatibility; use the new command for release convergence.

`scripts/clean.sh` now delegates to the safe completed-chain cache cleaner. It
requires an explicit lane and PASS receipt, acquires its lock, rejects traversal
and symlink caches, and defaults to listing rather than deleting. The old aggregate
`--clean` operation is rejected; it no longer offers to delete pinned `dist` and
toolchain inputs. `--clean-caches` on the new chain prunes only completed caches.

Validation: 10 planner/audit/cleanup unit tests passed; Python/JS/shell syntax and
source-map freshness checks passed. Dry runs covered j4 and explicit bootstrap j8;
no Clyth, Go or Zig build was launched. A real end-to-end run of the new orchestration
is pending the user's authorization to resume compiler builds. The earlier
source-only compiler changes remain uncompiled and unpromoted.

Cleanup removed exactly eight `zig-local`/`zig-global` cache directories from the
completed `og-native-links/{compiler,branch-compiler,helper-compiler,verified-compiler}`
lanes: 392,077,312 allocated bytes (373.91 MiB). Their exit receipts were successful
and a host process check found no build using them. All four compiler binaries,
production compiler/runtime hashes, LLVM/object trees, receipts and logs were
preserved. Details: `.build/docs-tooling/cleanup.json`. Workspace remains about
10.08 GiB; additional large historical trees were not deleted without checking
which parity/profiling consumers still need them.


## Inductive lifecycle work — 2026-11-15; SOURCE ONLY

This section supersedes the earlier description of the current ownership replay
and workspace size. **No Clyth, Go or Zig compiler was invoked.** These changes
are uncompiled, the new compiler self-tests and fixtures are unexecuted, and no
new H2 admission, lock reduction, throughput or promotion is claimed. Keep the
promoted compiler/runtime and frozen H2 sources as the comparison baseline.

### Implemented source boundary

`core/og_owned_source.clyth` now has one chronological lifecycle verifier,
`og_owned_verify_lifecycle`, replacing the separate transfer/initial-forest
cleanup decisions. It consumes the extracted source trace before any candidate
facts are published to the authoritative OG graph. The ledger is compile-time
compiler state, not target runtime metadata.

- `OGOwnedRead` records backing, source slot and topology generation, including
  known-null field reads. `OGOwnedStore` carries before/after and source versions.
  A fresh local allocation's zero-initialized pointer slots establish the base
  case; missing external provenance does not establish this base case.
- Before each store, intervening reads must match the ledger's slot value and
  generation and have live backing. A -> B -> A cannot revive the old generation.
  The receiver/source evaluations occur before the store event. A duplicate store
  leaves topology version and slot-delta count unchanged.
- A root or exactly one checked container slot supplies cleanup authority for
  each live allocation. A different established owner can change only via the
  checked copy/clear transfer. Borrow cycles remain separate from the acyclic
  cleanup-owner forest. The ledger checks owner/value survival again after any
  overwritten subtree is retired.
- Retirement needs the final use of the exact backing to precede it, including
  transitive readonly helper uses. The old non-retaining-call path recorded only
  actual argument evaluation; that was insufficient for helpers that follow
  child/queue fields. `og_owned_duration_footprint` now records the reachable
  closed pointer footprint once per reachable node per actual, with a visited
  set for borrow cycles. This is conservative, not a claim that every field is
  actually read. Narrowing it later requires a verified callee read summary.
- Every successful check creates a fresh per-store retirement schedule. Rechecks
  replace rather than append cleanup. Lowering requires `lifecycle_closed` as
  well as a current valid program/plan; it consumes the checked store role and
  retirement list. Profiling emits reads, stores, real slot deltas, ownership
  deltas and retirements as `CLYTH_OG_LIFECYCLE`.
- Statement/condition occurrence schedules now distinguish repeated iterations
  and repeated helper ASTs. The opt-in exact-topology walker rejects revisited or
  unknown backing. It is bounded specialization of a closed graph, **not an
  inductive proof of an arbitrary runtime-sized scheduler**.

Expanded admission remains behind `CLYTH_OG_CALL_FRAMES=1`, default off. Ledger,
cleanup and occurrence representation changes still affect the default compiler
implementation and require regression validation; the gate is not a substitute
for those tests. No new runtime switch or H2-specific trusted whitelist was added.

`core/og_owned_lifecycle_test.clyth` is wired into `--core-ir-self-test` and covers
22 diagnostic checkpoints, including stale source/destination versions, no-op
stores, ABA, null, retired reads, transfers, cyclic borrows, late uses, transitive
helper footprints and repeated cleanup derivation. These are source expectations,
not passing results. `og/static-cleanup/tests/call-frame-cases.json` now includes
nine unexecuted production cases: the earlier five plus finite list traversal,
per-iteration queue transfer, retained-alias rejection and unknown raw mutation.
The positive cases require native emitted operations and allocation balance;
negative cases require guarded calls. Do not weaken these assertions to obtain a
pass without diagnosing the cause.

### Correction to the previous architecture handoff

`core_deferred_source.clyth` DOES supply restricted source-derived machines to
`core_retained_verify`, and `lowering/llvm_deferred.clyth` consumes their cleanup
plans. The claim that the checker has no production extractor was stale; its
source comment and visual map have been corrected. What is missing is a general
scheduler shape/lifecycle extractor, not every retained-state integration.

The retained checker proves safety of reachable (node, held, borrow-mask) states
and that each held state has a path to discharge. It deliberately accepts pending
cycles such as EAGAIN. That is **not** a termination proof, an OS fairness promise,
or proof that every execution eventually cleans up. Loop progress and eventual
completion must not be inferred from its reverse-reachability bit.

### The induction still required for runtime-sized scheduler admission

Use an invariant over a symbolic population, not over a fixed number of source
allocations. Keep three independent relations:

1. `Own(backing, token)` gives one live cleanup authority. Its container relation
   is acyclic; a transfer changes the token location without copying backing.
2. `Link(slot, backing, incarnation)` is a usable non-owning edge. Its topology
   can be cyclic. A live link must be backed by a live allocation/projection and
   all permitted consumers must be known. Dead unobserved pointer bits are not
   a live link and cannot be resurrected as one without reinitialization.
3. `Use(alias, interval, backing)` covers local, callback, IO, queued work and
   external aliases independently of topology membership. Detaching a node does
   not discharge these intervals automatically.

Backing identity is `(allocation origin, activation, projection, allocation
version)`. Topology incarnation is distinct: close/reopen of the same live node
changes its shape facts without changing its address or allocation version. A
join keeps equality only when the exact identity/version agrees; otherwise use
an explicit disjunction or reject the native certificate. Do not truncate a path,
collapse indexed elements, or merge connection regions to force agreement.

At public helper boundaries require a stable shape predicate `I`. Inside a
multi-store operation, use transient predicates `J0 ... Jn`: the structure may
be temporarily inconsistent, but every next access has live backing, one cleanup
owner remains, and no unaccounted observer can inspect the broken topology.
Prove `{I and pre} body {I and post}` for every mutation reachable in the closed
family. Constructor establishes I; detach/close consumes its topology part;
destruction additionally consumes the separate alias and cleanup obligations.
This is ordinary compile-time proof data; no per-request membership table,
reference count, epoch check or common lifetime arena is implied.

| Transition family | Entry obligation | Preservation / exit obligation |
|---|---|---|
| Construct / open | Fresh or previously detached exact backing; empty queue ownership; live distinct parent | Finite sibling membership with reciprocal edges, correct head/tail and parent; one owner for each allocation |
| Append / unlink | Exact predecessor/successor positions, distinct nodes, unchanged backing | Update the exhaustive incoming positions; removed links cease to be usable before retirement |
| Queue set/unset/pop | Selected array element has exact queue backing, node not multiply enrolled | Queue head/tail and backlinks agree; parent queue/list identity stays distinct from the node's own queue |
| Relocate | Source open/non-root, destination distinct/detached, exclusive effect footprint, no undisposed destination queue | Substitute source position, transfer exactly one queue owner where required, detach source, preserve every surviving pointer identity |
| Close / recent-ring reuse | Covered old membership and all affected neighbors; exact ring element | Invalidate old topology incarnation; discharge old queue; reuse address only with a new shape proof |
| Rebind / recursive update | Ancestry relations and alias exclusions preserved across calls | Each SCC member preserves the same shape contract; prove a separate decreasing measure for recursive progress |
| Callback / IO / generic call | Closed target effects and all live alias intervals, or a guarded boundary | Reestablish invalidated facts after replacement/reentry; do not reuse an old proof just because the pointer is unchanged |
| Retire / exceptional unwind | No usable incoming link or outstanding alias requiring backing; one cleanup token | Exactly one discharge; account for partial construction and all previously performed topology writes |

For relocation's child loop, let the original child chain be the disjoint
concatenation `P ++ U` and let `cursor` be head(U), or null if U is empty:

- Every node in P has parent=destination; every node in U has parent=source.
- `next` links and node backing/allocations are unchanged. P/U are finite,
  non-overlapping list segments; source and destination are not members.
- The same frame owns all required backing across the iteration; children remain
  borrows, not newly owned descendants of destination.
- The step writes one parent, advances over the SAME unchanged next edge, and
  decreases `length(U)` by one. Exit gives the new parent for every child.

The base case is P empty. Preservation follows from the verified field write and
unchanged next relation. This proves arbitrary length without emitting a runtime
length calculation or unrolling by compiler budget. It does NOT cover arbitrary
body mutation, callback retirement, aliasing cursor with destination, or cycles
in the sibling-next chain. Those require another invariant or guarded handling.

Drain loops (`while parent.firstChild != null`) use the number of remaining
members of that parent's child chain, with a proved removal per step. Ancestor
walks use tree depth. The recursive Rebind/Exclusive/Increment/Decrement family
needs verified contracts for its SCC and measures for the actual recursive edges;
"the type looks like a tree" is not a proof. `h2ScheduleProceed` crosses a real
callback and therefore needs its target-specific lifetime contract or retains
protection across that interval. No waiting-loop eventual-progress assumption is
needed merely to show that backing remains live while the loop waits.

A field write invalidates exactly the dependent shape/version facts. Unknown raw
writes, erased casts, unresolved indices, callbacks or cross-thread escape are
explicit unknown effects, not an empty delta. Calls compose actual/formal backing
substitutions and read/write/retire/escape footprints. For recursive effect
summaries, use deterministic SCC worklists and a finite set of source projection
atoms; union effects monotonically. An unrepresentable projection becomes unknown,
not a shortened path. Safety contracts are checked for every body/edge in the SCC
under the common invariant; a guessed recursive no-effect summary is not evidence.
Separate these finite summary iterations from the loop termination argument.

### Concrete next implementation boundary

The next complete slice is **symbolic member identity + effect-closed list/tree
predicates + operation summaries + consumers**, together across these files:

- `lifetime/lifetime.clyth`, `core/og_source.clyth`,
  `core/og_projection_source.clyth`: exact embedded stream/connection backing,
  indexed recent-ring identities, allocation versus topology versions, unknown
  mutation and external uses. Current closed groups accept fresh heap objects,
  not all these embedded/indexed identities.
- `core/og_owned_source.clyth`: replace bounded occurrence expansion for a
  certified list schema with the prefix/suffix invariant; keep the event checker
  as the exact transition checker, not a second conflicting ownership solver.
  A generic schema must be checked from operations, not H2 function names.
- `core/core_ir.clyth`, `core/core_statements.clyth`, `core/core_calls.clyth`,
  `core/core_passes.clyth`:
  retain proven link/owner roles, backing substitution and effect versions through
  rewrites; an incomplete Core body must carry the same contract into source
  lowering. Scalar/CFG machinery need not be replaced to do this.
- `lowering/og_lowering.clyth`, `llvm_ownership.clyth`, `llvm_calls.clyth`:
  consume ONE verified contract for parameters, link loads/stores, queue moves
  and cleanup. A field family cannot mix unregistered native writes with generic
  metadata lookups. Keep an explicit guarded entry/boundary until every consumer
  is migrated or has a proven transport conversion.

The public-boundary fixture must span construction -> append/relink -> child
loop -> queue transfer -> source retirement -> destination use -> teardown,
then repeat through reopen/ring reuse. Pair it with wrong-parent-queue retirement,
late alias, callback replacement, unknown write and separate-connection controls.
Cover early/exceptional exits. Only after those compiled checks pass should H2
LLVM and operation counters be inspected. The existing bounded fixtures do not
certify this larger slice. Do not enable a scheduler native path from booleans
such as `connection alive`, `opened`, `thread confined` or `effects_closed` unless
extraction actually establishes their complete lifetime obligations.

### Cleanup and noncompiler validation

Aggressive cleanup reduced allocated workspace size from roughly 10.83 GB to
**1.83 GB decimal (1.70 GiB)**, below the requested 2 GB. Removed inactive caches,
obsolete generated ELF/object/stripped outputs and bytecode; losslessly compressed
historical LLVM/log/JSON evidence. Exact paths/hashes are in
`.build/workspace-cleanup/result.json` and `final-pass.json`. Pinned toolchain,
compiler/runtime/C reference inputs, final selected servers and essential evidence
remain. Historical paths may now have `.gz`; their former raw files or superseded
executables are not promised to remain available. User sources were not deleted.

`compare_builds.py` now compares decompressed `.ll.gz` as well as raw LLVM, and
rejects conflicting duplicates. All **15 Python planner/cleanup/comparison tests
passed** against mocks/synthetic files; these did not launch a compiler. That
validates build tooling only, not the Clyth edits. The source-map generator is
refreshed with the lifecycle functions and corrected retained integration.

Final read-only checks for this pass: all 49 frozen H2 file hashes match; the
promoted compiler and runtime plus both preserved compiler references and C H2O
comparator match their cleanup pins. Source-map freshness and generated JavaScript
syntax checks pass. Last measured allocated workspace size: 1,826,144,256 bytes
(before the final small documentation/source edits). None of these checks compile
or execute the modified Clyth code.


## Symbolic traversal implementation and requested throughput — 2026-11-15

The user lifted the source-only restriction specifically to build the latest
self-hosted compiler, compile Clyth H2O with it, and run Clyth-only throughput.
No Go compiler or native-C throughput run was used. No promotion or self-rebuild
convergence claim is made.

### Source changes now compiled

`core/og_shape.clyth` checks successor segments, parent forests, and prefix-safe
reparenting. The loop schema in `og_owned_source.clyth` recognizes an unchanged
successor, exactly one cursor advance, effect-closed scalar work, and optional
parent writes to fixed backing outside the segment. The unconsumed suffix is the
termination measure. Ancestor walks that stop before the null edge have a
separate exit rule. Destination ancestry, cyclic/unknown successors, wrong backing
types, unsupported mutation and hidden cleanup consumption reject admission.

`lowering/og_lowering.clyth` consumes the symbolic read/write contract and emits
one ordinary loop per accepted call occurrence. It does not emit one body per
known node. Non-owning parent writes cannot compete for cleanup ownership or
silently discharge an existing owner. Subsequent source statements receive the
updated slot generations and final cursor identity. Fixed-root witnesses use
source order rather than map iteration order. The existing exact replay remains
available for other closed bodies whose temporal effects it can establish.

`CLYTH_OG_CALL_FRAMES` and its compiler admission branches were removed; no new
feature flag replaced them. The release wrapper no longer injects that obsolete
variable. Invalid proofs still retain guarded handling. No V3 solver, custody
merge, runtime shape table, refcount or Go implementation was introduced.

The Core self-test now includes 15 shape checkpoints and 23 lifecycle checkpoints.
The production manifest contains 12 cases, adding repeated symbolic reparenting,
callback interference and ancestor stopping. The IR gate requires proof markers
AND actual loop headers/backedges, so unrolled straight-line output cannot pass.
All 19 Python tooling/synthetic-IR tests passed. **The new Clyth tests compiled
into the candidate but were not executed in this throughput-only request.**

Admission boundary remains explicit: the current source producer establishes the
shape from a closed exact-backing group (still at most 64 source allocations).
The kernel/body rule is population-independent, with a 2,048-node source self-test,
but this does not establish the predicate for arbitrary runtime-created H2 stream
populations. Embedded stream backing, indexed recent-ring reuse, recursive whole-
lifecycle summaries, callback/IO aliases and consistent native/generic field
consumers remain the integration requirements. Do not claim this source change
has closed H2's complete scheduler lifecycle. The measured unchanged H2 output
below confirms that no new H2 code-generation benefit occurred in this run.

### Build and measurement receipts

First failure is retained under `.build/og-shape-run/compiler/`: the build exited
2 after 24.56 s with parse errors from three extra closing parentheses in the new
source. Those were corrected before the successful build. Its failed-input source
hash manifest and zero-live compiler audit remain available.

| Successful stage | Executable launching the build | Jobs | Through process exit | Compiler shutdown |
|---|---|---:|---:|---|
| Canonical compiler | `dist/clyth/clythc` | 4 | 87.235 s | entities/regions/guards all zero |
| Frozen H2 server | `.build/og-shape-run/compiler-fixed/program` | 4 | 14.963 s | entities/regions/guards all zero |

Compiler candidate SHA-256:
`63353cfc534ebe56197b4574b60db0ded060569b701f35cb6a4f63420f46fa24`.
H2 server SHA-256:
`0fcd7262975072640c15a253e9c314a88f167f2954b2711341c9446d05e1e61e`.
Both link logs include `dist/clyth/libclyth_og.a`, SHA-256
`9285799342541c3dbe335903f190d0fc1075bb431a3d8a4b5fb0a0ab2b17045a`.
Pinned Zig 0.16.0, O2, debug disabled, static musl, no LTO, fresh local caches,
and CPU affinity 2,4,6,8. Per-phase/link/exit records, exact commands and source
pins are in the two successful stage directories. Peak reported RSS was
2,125,996 KiB for the compiler build and 284,860 KiB for the H2 build.

The sandbox rejected the local socket operation before requests were issued;
that record is in `throughput/`. The authorized host run is in
`.build/og-shape-run/throughput-host/h2o-pair.json`. The benchmark now permits
omitting `--upstream` and explicitly supports `--throughput-only`; it records the
separate correctness/audit suite as NOT_RUN rather than claiming a pass.

Reproduction (after the two builds; no compiler competing for CPU):

```sh
PYTHONDONTWRITEBYTECODE=1 TMPDIR="$PWD/.build/source-review" \
  python3 og/scripts/benchmark_h2o.py \
  --clyth .build/og-shape-run/server/program \
  --work .build/og-shape-run/throughput-host \
  --throughput-only --server-cpu 2 --client-cpu 6 \
  --trials 6 --requests 65536 --warmup 4096
```

Use a fresh `--work` directory for a repeat. Workload: HTTP/2 plaintext, GET /,
13-byte response, one connection, pipeline 16. Six trials checked every response
body and clean process exit; no protocol/body errors occurred. Timing excludes
auditing. CPU/request includes server setup/shutdown and divides by warmup plus
timed requests, matching the established harness.

| Metric | Median | Trial range |
|---|---:|---:|
| Throughput | 57,386.66 req/s | 57,270.22–58,017.67 |
| p99 | 334.84 us | 329.37–336.43 |
| Server CPU/request | 17.316 us | 17.158–17.365 |

**All 37 emitted H2 LLVM units and the executable match the previous preserved
H2 build byte for byte.** `server-comparison.json` records the comparison.
Therefore the fresh result is not a demonstrated compiler optimization gain.
No native-C comparison was rerun. Server zero-live auditing, focused correctness,
and self-rebuild convergence were not rerun in this throughput-only pass.
The promoted compiler/runtime remain unchanged.

Cleanup removed four completed Zig caches (162,226,176 allocated bytes), then
losslessly compressed and hash-verified 118 compiler LLVM units, saving a further
199,266,304 bytes. Candidate/server binaries, objects, receipts, source hashes and
logs remain. Workspace is about **1.96 GB decimal**. Exact cleanup evidence is in
`.build/og-shape-run/cleanup.json`.
