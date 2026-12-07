# Core optimizer inventory

Baseline: verified Core-storage-forwarding source, SHA256
4924f639c56b0d0a1e4c38717aba04c6a223723d1ae505270f749ebac4e75c04.
Audit examines the executable pass pipeline in lowering/llvm_core_ir.clyth and
its Core implementations, rather than counting pass names as complete features.

| Category | Baseline status and scope | Action in this pass |
|---|---|---|
| Copy propagation/elimination | Scalar slot forwarding; exact inline-result conversion propagation; readonly entry snapshots and call snapshot forwarding | GENERALIZED: temporal observation windows across later writes, with conservative barriers |
| SCCP/constants | One traversal of int64 constant arithmetic/comparisons, excluding division/remainder; no full sparse conditional lattice | Deferred pending measured benefit beyond LLVM |
| Dead instructions/stores | Backward SSA liveness; local overwritten scalar-slot stores | Preserve, regression gates; no general aliasing-memory DSE |
| GVN/redundant expressions | Block-local pure scalar CSE with typed textual keys | Partial; cross-block/memory GVN deferred |
| CFG/unreachable | Constant/redundant branches, unreachable marking, phi repair, empty jump threading | Preserve |
| Branch/if simplification | Constant conditions and equivalent successors; source null guards | Partial; no general predicate lattice |
| Ranges | Checked byte extents, bounded stack snapshots and specialized loop facts | No general interval/range solver; defer |
| Null checks | Dominating exclusive source null-test edges with SSA-specific witnesses | Implemented, preserve verifier and malformed-IR tests |
| Bounds checks | Typed sequence operations and explicit native readable extents; raw indexing retains existing unchecked semantics | Do not invent or remove language checks |
| LICM | Address induction/reduction recognition; ordinary LLVM LICM | No general Core LICM, deferred |
| Loop canonicalization | CFG threading and natural-loop/dominance facts | Partial; no speculative loop rewrite |
| Nonescaping slots | Single-store scalar promotion; bounded private primitive arrays and record snapshots | Implemented subset; general mem2reg left to LLVM |
| Storage coalescing | Named-local return storage and fresh temporary extraction | Completed prior pass, frozen |
| Temporary elimination | Fresh closed-value projections and storage forwarding | Completed prior pass, frozen |
| Aggregate scalarization | Layout-visible field extraction, observation records and stack snapshot placement | Partial; LLVM SROA handles machine representation |
| memcpy/memmove/fill | Native copy emission and byte-load idioms, no general Core loop recognizer | Deferred; overlap and loop order require proof |
| String/view propagation | Intrinsic length/index/equality, borrow roots, return storage | GENERALIZED coverage: character literals admitted using existing decoder; readonly string proofs now apply to more byte-processing bodies; no string algebra rewrite |
| Search/contains/copy/fill/reductions | Verified add reductions, byte coalescing and address induction; container observers | Partial; avoid duplicating target vectorization |
| MECC cleanup | Readonly snapshot elision, frame demand, borrowed observation records, bounded native byte proofs | GENERALIZED: snapshots removed only if all observations precede invalidating effects |
| Specialization/body deduplication | Existing canonical visibility and specialization identity caches; deterministic partitions | Preserve; textual equality alone is not equivalence |
| Interprocedural facts | Verified borrow/effect contracts, bounded scalar substitution, cumulative inline budgets | Implemented subset; no unrestricted interprocedural SCCP |
| Cold exception/cleanup outlining | Ordinary lowering and LLVM decisions | No general Core outlining, deferred absent measured oracle |
| Register allocation/spilling/scheduling/instruction selection/ABI registers | LLVM backend responsibility | Intentionally left to LLVM |

All reusable proofs use exact typed inputs and ownership/effect information.
Unknown behavior must retain fallback. No implementation is copied from QBE or
another compiler. Missing categories are not added just to populate this table.
The scalar CoreFunction subset is not universal coverage of the whole compiler;
unsupported bodies still use existing lowering, with separate Core ownership
projections where already implemented.

The fresh instrumented self-build reports 15.13 accumulated seconds in lowering,
3.65 in Core construction, and 2.50 in Core passes. These durations nest and may
overlap parallel work. The backend window is 20.02 seconds. This identifies
meaningful compiler costs without treating summed phase durations as wall time.

Validation of the unchanged optimization categories uses the existing extensive Core self-test and focused/foundation/acceptance suites. New regression coverage isolates both retained changes and checks enabled/disabled output, code shape, alias fallback, all 256 byte values, and heap balance. No claim is made that partial categories became complete.

## Coverage limits found during the workload audit

Character comparisons now enter Core. Character arithmetic (`ch - '0'`), complex managed constructors, and unsupported control/effect combinations still use fallback lowering. Completing all of those would require a separately scoped semantic-coverage change; this batch does not silently reinterpret their promotions or exceptions. The common JSON parser uses `literal4` for true/false/null, so the measured general `YYReader.literal` win is not claimed as a whole-parser acceleration. `web_token` is used by request method/header and response header validation.
