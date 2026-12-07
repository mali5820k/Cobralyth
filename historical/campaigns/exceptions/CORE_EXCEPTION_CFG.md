# Core exception representation

There are two cooperating Core representations, matching the compiler's existing
scalar SSA and aggregate/body lowering split. This is not a claim that all
aggregate expressions have been converted to scalar Core SSA.

## Scalar CoreFunction

`ExceptionPending(call)` is a bool instruction dependent on an exact earlier
internal call in the same block. The verifier rejects a non-call dependency,
a native-ABI dependency, a non-dominating/dead definition, and an intervening
call or destruction effect. Its branch selects a normal successor or a cold
exceptional successor. Owned argument snapshots and entry copies are dropped
on that exceptional successor before `Raise` propagates the pending packet.

`PointerNonnull(pointer)` selects the dereference successor or a typed
`Raise(NullPointerException)` successor. Existing non-null/range facts eliminate
only proven redundant guards. Explicit source null comparisons stay ordinary
branches. The existing ownership verifier requires destruction on both return
and raise exits. Complete, verified exception-free Core bodies may omit a call
status check; unknown bodies remain conservative. Pending checks are not moved
through scalar inlining without a corresponding exception proof.

## Structured CoreExceptionRegion

Typed source try/catch constructs a graph of body, dispatch, handler, join, and
propagation nodes before LLVM emission. Every body/handler has a normal and
exceptional successor. Dispatch nodes carry a resolved semantic type/layout and
ordered match/miss edges. A verifier checks stable IDs, all successor shapes,
typed ancestry, handler bodies and terminal edges before emission. Source
statements inside each body retain the established aggregate/body lowerer.

The LLVM emitter consumes this graph rather than interpreting the parser's
handler chain directly. A try-body failure enters its current cleanup and then
typed dispatch; a handler failure propagates through its parent context.
Unmatched dispatch cannot disappear or silently become normal continuation.

## Path-specific cleanup proof

`CoreExceptionCleanup` records the exact initialized lexical scopes from the
failure point to the handler boundary, innermost first. It records scope identity,
value-cleanup count and MECC-root count. The verifier rejects stale counts,
changed identities, non-reverse order or a changed boundary. Emission executes
value cleanup, lifetime cleanup and root retirement in each recorded scope.
The witness is rebuilt at the exit; no validity is reused across a mutation.

`CoreExceptionConstruction` separately records completed parents and initialized
fields, with nested construction plans and handler depth. It excludes the
incomplete receiver's destructor. Arrays expose only their initialized prefix
while construction is pending. Expression temporaries, returned storage and
call-result custody stay registered until their normal transfer succeeds.
A cleanup obligation is retired before invoking a potentially raising destructor.

Identical initialized cleanup exits share cold labels. This does not merge
partially initialized states or reuse an ownership proof across an effect.
`core_cleanup_nothrow` treats pointers/unknown cleanup conservatively; it does
not confuse unobservable copying with the ability to release a last owner.

## Transport and boundaries

A thread-local owned packet carries the typed payload, parent-layout descriptors,
message, source location and a bounded explicit call path. It does not discover
machine frames, install signal handlers or use libunwind. Packet values use
normal value copy/destruction and a MECC estate so escaping catch borrows retain
backing storage. Thread/Promise failure state owns a packet and each get/join
clones the typed value before re-raising in the consumer.

Uncaught main-boundary exceptions finish generated cleanup, report a diagnostic,
and exit 70. A second exception during active exceptional destruction is a fatal
cleanup failure (71). Ordinary C callback entries enforce a propagation barrier;
worker wrappers explicitly translate their caught failure into Promise state.
Arbitrary invalid-memory faults are not converted to NullPointerException.
