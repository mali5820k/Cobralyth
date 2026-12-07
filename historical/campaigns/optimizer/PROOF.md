# Legality and scope

## Observation windows

An entry snapshot of a primitive closed sequence (string or one-dimensional
primitive array) may be replaced by its source when the existing copy-elidable
ownership certificate permits it and every observation precedes every potentially
invalidating effect on every reachable path. No source/caller disjointness is
assumed. The original storage may alias an output argument.

The pass inspects all live uses. Only length, scalar element reads, intrinsic hash,
string equality, and the snapshot's own cleanup are accepted. Return, argument
snapshot, call argument, address/copy identity, escaping borrow, and other uses
reject the candidate. Primitive element reads cannot run user destructors.

A backwards monotone may-reach-observation analysis includes all reachable CFG
edges and loop backedges. For each possible barrier, an observation later in that
block or reachable through a successor rejects forwarding. Calls (including native,
callback and TLS-unknown behavior), other snapshots/cleanup, nonlocal writes and
unclassified operations are barriers. Verified compiler-local scalar slots cannot
escape and do not invalidate input storage. The opcode whitelist deliberately
requires review when new operations are added.

There is no speculative read, dynamic guard, code duplication, or new foreign
attribute. No effect summary is inferred for unknown foreign code. The proof is
recomputed from current verified IR for each candidate; no cached temporal fact
survives mutation. Existing pass management invalidates operand/use facts and
verifies the transformed Core. This pass changes no CFG edge. A removed copy is
not subsequently selected for private stack storage.

Cost limits: at most 256 blocks, 4096 values, 200000 dataflow visits, and eight
candidate attempts per function. Exceeding any bound retains the snapshot.
Profitability is structural: a complete snapshot and its matching cleanup vanish,
without adding runtime work. The existing pure-observer pass handles functions
with no writes/effects, so they bypass this additional analysis.

Regression oracles cover reads then writes, writes then reads, conditional writes,
loop backedges, a whole read loop followed by mutation, primitive arrays, and
unknown-call fallback. Aliasing tests pass the same backing storage through both
arguments. Core self-tests exercise valid transformed IR and a non-elidable copy.
Heap interception checks enabled/disabled executions for outstanding allocations.
Exceptional/unknown effects remain barriers; no exception edge is moved.

## Character literals

Core construction previously rejected existing character literal expressions,
forcing whole functions through fallback lowering. Admission now uses the exact
same bootstrap_char_literal_value decoder as fallback and the existing char
semantic type. It introduces no syntax, conversion rule, or representation.

All 256 byte values and escape literals are compared against numeric oracles in
both modes. The real web_token validator is checked at first and last byte,
including NUL, empty input and invalid high bytes. Unsupported character
arithmetic still falls back. Once a function is admitted, existing typed Core
verification, snapshot observation proof, CFG/CSE/DCE and inlining rules apply.
No new alias or ownership assertion is attached merely because a literal exists.

The public web and JSON libraries are unchanged. The completed return-storage
implementation is unchanged. Standard target-dependent work remains in LLVM.
