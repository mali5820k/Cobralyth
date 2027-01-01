# Module sharing and qualification

## What assignment means

In a sharing module, binding another name to an eligible live identity-bearing object borrows that object. Writes to scalar fields through either name are visible through both. Rebinding one alias changes only that alias. Numbers and booleans copy. Counted strings retain value semantics when rebound or concatenated. Fixed-length arrays copy their elements on ordinary assignment. A newly constructed object or an owned factory result still has an owner. In a copying module, assigning a copyable value creates an independent value. An explicit view borrows. In either mode an available deepCopy() requests independent storage. A consuming operation or explicit transfer moves the cleanup obligation when the transfer commits. Dropping a borrow leaves its owner live. In share mode, clearing the original name can leave another local whole-object alias responsible for keeping the object live. In copy mode a view alone cannot do this.

A borrow of an element or owned field depends on its specific backing. Release, replacement, clearing, and operations that move that backing end the borrow. A change to a distinct field can preserve it. Growth depends on the representation and operation. An API that returns an independent value continues to do so. A binding cannot extend the lifetime of a local, temporary, or arena past its verified boundary.

The declaring module determines ownership semantics. An imported interface promises only its verified parameter, result and callback effects. A read after a join or in a handler requires live backing on every path that reaches it. A failure before a replacement commits leaves the old object and cleanup obligation in place. An opaque routine needs evidence before callers can rely on preservation. The lifetime proof is static. The v1.1.0 project generator selects sharing. Existing projects with no setting keep copy semantics.

## Qualification matrix

Use the linked tests to reproduce the decisions from a source checkout. Each verified row applies to the listed cases. The [examples and limits](../SHARING_LIMITS.md) explain how to distinguish an ended lifetime from a missing proof.

| Behavior | Status | Evidence |
|---|---|---|
| Local vector view selected in one or both branches followed by a common return | verified | [Separately compiled caller, both mutations, expired inputs and local escape](returned-choice.py) in all three spellings. |
| Inferred returns, forwarding, projected fields, multi-input results and stale compiled dependents | verified | [Return matrix](returned-views.py) and [packet demo](demo/) |
| Copyable assignment in copy mode, sharing assignment, alias rebinding, independent deepCopy, project and module defaults | verified | [Project, migration, and managed collection probes](build.py) |
| Scalars, string assignment and concatenation, and a fixed-length array with a subsequent element write | verified | [Same source and independent expectations](frame-reader/value-assignment.clyth), [mixed-mode build runner](frame-reader/real_programs.py) |
| Record and mutable collection identity, scalar writes, owned fields, partial construction and release order | verified | [Path and collection cases](build.py), [HTTP request checks](http-semantics.py) |
| Module vectors, indexed elements, temporaries, factory failure, handler-local writes | verified | [Borrow parity](frame-reader/parity_probes.py), [handler checks](frame-reader/borrow_probes.py) |
| Two selected borrows through nested loops, records, module returns and rejected escapes | verified | [Composed cases](frame-reader/composed_probes.py), [loop coverage](frame-reader/loop_probes.py) |
| Callback may clear on return and preserve on one typed throw, through two separately compiled forwarders | verified | [Paired executable and stale-read cases](frame-reader/exit_contracts.py) |
| Changed exception category, same category with caught message, propagation through an unmatched catch, enclosing catch and two throws of one type around a clear | verified | [Outgoing-exit cases and false target](frame-reader/exit_contracts.py) |
| Duplicate arguments, reordered arguments and branch-selected vectors on normal and exceptional exits | verified | [Alias and stable-predicate matrix](frame-reader/exit_contracts.py). Reassigning the predicate or selecting the affected owner rejects the read. |
| A view held by a separately compiled scalar observer of an incoming vector, through a conditional callback, direct clear, or nested handler | verified | [Observer, empty-input bounds, handler and release tests](frame-reader/borrowed_visitor.py). The caller and producer are independently built with all three spellings. A preserving throw cannot revive a borrow that was already stale before the call. An unavailable index must enter the bounds handler before the callback runs. The bounds tests check the exception message and reject an unexpected normal return, including zero. Observer tests compare the full integer result before exiting so that a difference of 256 is detectable. |
| Two independent choices select an element and a vector to clear. Opposite choices made by the same unchanged boolean preserve the view on return and on a destructive throw. | verified | [Selected owners and independent predicates](frame-reader/borrowed_visitor.py) |
| Contract and target implementation changes, two stale dependency hops and clean rebuild | verified | [Incremental rebuild cases](frame-reader/exit_contracts.py) |
| Vector of records with owned scalar buffers, separate Stamp vector, element/child view invalidation, returned elements, copied wrappers and rejected escape | verified | [Managed record checks](frame-reader/managed_exit_contracts.py), [native release audit](frame-reader/nested-exit-audit.c) |
| Reading a scalar field or a literal-index element of an owned vector through a restored incoming record | verified | [Mixed-module managed helper and native nested release checks](frame-reader/managed_observers.py). All nine caller/provider spelling pairs run against independently compiled modules. |
| Reading or updating through a copied wrapper in a preserving handler, including nested handlers and translated exceptions | verified | [Captured-field cases](frame-reader/captured_fields.py). The expected value distinguishes the held packet from both wrapper objects. A clear before a throw, or on any other incoming path, ends the affected borrow. |
| Visiting two owning collections in order; the second may survive a typed throw that permits a clear of the first. Passing the same actual in both positions | verified | [Two-visit checks, including an extracted view and an explicitly rebound field](frame-reader/captured_fields.py). The earlier visit can invalidate a wrapper even if the later visit preserves its own argument. |
| Reading a copied field for the unselected collection after a conditional clear, including on a typed throw | verified | [Guarded field checks](frame-reader/captured_fields.py). Both boolean values run. Changing the predicate, reading the selected field or clearing the other owner makes the read invalid. |
| Extracting a field through a compiled helper and releasing its wrapper in a handler | verified | [Wrapper tests](frame-reader/extracted_fields.py). Releasing the wrapper expires its sibling alias. Clearing the vector expires the extracted packet. The two owners have separate lifetimes. |
| Continuing after a handler releases a wrapper, then growing a vector, assigning a fresh wrapper or throwing | verified | [Stack and heap cases with allocation failure on both incoming paths](frame-reader/extracted_fields.py), [actual release audit](frame-reader/nested-exit-audit.c). A failed allocation preserves the original exception. Each acquired resource is released once. |
| Releasing a record that owns a scalar vector, including a record that also borrows an external object | verified | [Stack and heap tests](frame-reader/owned_handler_cleanup.py). Actual buffer, descriptor and record lifetimes are audited. On forced allocation failure the new construction input is also released. Compiled extraction of the external field preserves its independent backing. |
| A nested handler releases a record declared within its enclosing try or loop. Returns, breaks, repeated iterations and unwinding release each acquired record and buffer exactly once. | verified | [Nested cleanup, bounds and allocation-failure cases](frame-reader/nested_handler_cleanup.py). Both heap and local records run, with separate audits of the record and a callback's vector element. |
| A typed callback visits an iteration-local vector containing records with owned buffers. A preserving throw leaves an element, a child buffer and a view in a copied record readable. A destructive exit or an earlier clear expires them. | verified | [Loop and two-argument forwarder tests](frame-reader/nested_handler_cleanup.py). Passing the same vector twice accounts for both visits. |
| Outer try joins after an inner catch releases an owner and returns or throws; an alternative fallthrough expires preexisting borrows | verified | [Continuing and stale cases](frame-reader/nested_exit_paths.py). Each of the owner, its alias, and its field view is exercised on stack and factory-backed records. |
| Unsaved project/module settings and editor corrections for indexed borrows | verified | [CLI and LSP comparison](workloads/editor-borrows.py). Copy-mode plain assignment and explicit deep copies stay usable after clear. Removing the view annotation in a sharing module keeps the same borrow and is never offered as a copy fix. |
| Native read cost in the compiler's generic scanner | verified | [Source and direct-owner control](workloads/compare-borrow-scanner.py). All four builds have identical native text and numerical output on the qualified x86-64 build. |
| A handler creates a separate local with a cleanup hook and releases an outer packet. The local drops once on return and the released packet cannot be read. | verified | [Handler-local cleanup and stale view](frame-reader/terminal_release.py) |
| Releasing an owner declared before two nested exception regions, then returning immediately. An integer or boolean literal or a void return may sit directly after the last catch. | verified | [Normal flow, earlier outer throws, conditional inner throws, native allocation failure and stale-read controls](frame-reader/terminal_release.py). The compiler rechecks the in-scope destructors at the release. Direct and forwarded returns produce identical executable text in the equivalent probes. |
| An inner handler releases an outer owner, followed by a scalar declaration and return, or by a call that can throw | verified | [Exit and cleanup probes](frame-reader/nested_exit_paths.py) cover stack and factory owners, the owner, a request alias and a child vector view. A typed handler can read them when every incoming throw precedes release. When a throw can follow release, the same reads fail at compile time. |
| Retaining an iteration-local element view in an outer record past reclamation | documented restriction | [Iteration and handler controls](frame-reader/nested_handler_cleanup.py). Destruction ends the borrow even if the next iteration allocates at the same address. |
| An ordinary conditional contains a handler that releases an outer record. The skipped arm can use the original view. The continuation frees exactly the records it still owns. | verified | [Nested branches, early exits, newly assigned records and stale-read cases](frame-reader/branch_cleanup.py). Both the local and heap cases compare all three spellings. The earlier compiler emitted an address on one arm that the other arm could not use. |
| A compiled visitor beneath an enclosing conditional may clear a known local vector on normal return and preserve it on a particular exception. Two different records may be released in opposite orders on different arms. | verified | [Accepted and rejected sources](frame-reader/branch_cleanup.py), [native destruction-order audit](frame-reader/branch-release-audit.c). A fresh exception cannot restore a view that was already stale at the call. |
| A conditional release combined with a change in the ownership of another field, an independently rebound record, or an active loan | documented restriction | The conditional cleanup join checks the identity of the incoming owners and fields. A different backing or loan needs its own verified join. Plain scalar edits that keep the backing are supported. |
| A handler releases a record with nested owned children and scalar vector buffers | verified | [Owned child cases](frame-reader/owned-child.py) cover local, returned and transferred ownership, including three record levels. [The observer](frame-reader/owned-child-audit.c) checks destructor entries, buffer frees and release order. A copied wrapper cannot make the released child live again. |
| Conditional replacements from a scalar record factory, with local arguments, an early return, or two successive replacements | verified | [Conditional factory](frame-reader/conditional-factory.py) tests local and compiled providers. [The cleanup audit](frame-reader/conditional-factory-audit.c) checks the failed result slot separately from the current owner and the already released original. |
| An arm replaces a scalar record owner and rebinds one or more aliases | verified | [Split and paired names](frame-reader/conditional-factory.py), [opposite owner orderings](frame-reader/branch-pairs.py). A read requires live storage on every incoming edge. Each live name selects its own pointer. A second alias to the discarded object expires. The test checks LLVM ordering and compares executable text for each spelling. |
| Assigning an existing object to a local after declaration | verified | [Late binding](frame-reader/late-borrow.py). A local may finish owning and start borrowing in the same straight-line scope. Self-assignment keeps the original owner. Plain copy, explicit transfer and deep copy have independent checks. |
| Retaining the earlier record while replacing an owned field on a conditionally selected receiver | documented restriction | [Reduced Packet case and two controls](../SHARING_LIMITS.md#replacing-a-field-while-an-earlier-object-is-still-needed). The [HTTP matrix](http-semantics.py) distinguishes the field-write restriction in share mode from an expired borrow in copy mode. |
| A local owns on one path and borrows on another | documented restriction | A conditional cannot change an outer binding from owner to borrow. Use a separate view of the selected live owner. General joins that mix cleanup roles need separate proof. |
| Unverified destructor effects and cyclic cleanup dependencies at a nested release | documented restriction | The [owned-field check](../../frontend/exceptions.clyth) accepts generated drops, empty hooks and direct zeroing of integer fields. Other hooks require verified effects. |
| Preserving a record with user cleanup during a scalar edit, rejecting an unverified destructive callback | verified | [Hook, scalar accessor and collection cases](frame-reader/collection_exit_contracts.py) |
| Owned Map and Set keys borrowed from a vector through a separately compiled lookup. Editing the caller's key after insertion leaves the original stored keys intact. Clearing the caller's vector expires its key view. | verified | [Public key and value APIs](frame-reader/collection_exit_contracts.py) |
| Map.get and Set.values return independently owned results. Their values remain usable after clearing the source table. Clearing the snapshot expires its own field views. | verified | [Map and Set checks](frame-reader/collection_exit_contracts.py) |
| Several selected names, checked mutation, replacement, nested loops, continue, break, early exit and exceptions | verified | [Loop matrix with independent value oracle](frame-reader/callback_loop_contracts.py) |
| Transfer before and after insertion commits, exception rollback and child destruction order | verified | [Published consuming workload](frame-reader/transfer_exit_contracts.py), [failure injection](frame-reader/transfer-exit-audit.c) |
| Local known-slot transfer with a scalar-observing catch. The old view survives success and expires on failed insertion. | verified | [Local handler cases](frame-reader/transfer_exit_contracts.py) |
| Mixed-mode generic Box of integer and managed vector, borrow-returning specialization, explicit copying and rejected use after owner destruction | verified | [Generic and whole-program checks](frame-reader/real_programs.py) |
| Native worker launch from an owner or exact alias, two lenders, argument evaluation in both orders, unrelated scalar work, required join | verified | [Routine checks](frame-reader/routine_borrows.py). The worker cannot access unchecked shared state. |
| Real file decoder, HTTP/H2 package and service, compiler placement planner, native invoice, array and JSON configuration applications | verified | [Frame reader](frame-reader/verify.py), [HTTP/H2](http-semantics.py), [compiler planner](build.py), [whole programs](frame-reader/real_programs.py) |
| The published compiler’s generic-argument scanner reads a mutable token vector through a separate module. A shared edit changes the closing position from 6 to 5. A deep copy keeps 6. | verified | [Original scanner and CDB workshop type spelling](frame-reader/compiler_tokens.py). All six equivalent builds report the same closing positions and malformed-input message. Six calls using released storage fail at the argument. The four plain assignments deliberately expect different results in the two modes. |
| The callback, two-arm cleanup join, and loop together, including zero and repeated iterations, break, continue, early return, copied record fields and exception unwind | verified | [Loop cases with independent sums and two native release audits per accepted build](frame-reader/branch_cleanup.py). A later read of the expired child or stored field fails in all three spellings. |
| Published CDB invoice workshop, independently compiled CDB in each mode, record/replay/changed input and invalid quantity | verified | [Six complete builds with a trace reader and allocation audit](frame-reader/invoice_workload.py). Each recorded tape has 21 observed events. The audit independently checks one invoice destruction and free on every tested exit. A read after destroying the transferred invoice is rejected. |
| Instruction and relocation parity, checked versus erased callback contracts, and a hand-written C indirect dispatcher | verified | [Native comparisons](frame-reader/callback_codegen.py) |
| Calling a mixed-mode helper on an independent copy and on a borrow, with observable copy constructor and destructor counts | verified | [Six compiled clients](frame-reader/real_programs.py) |
| Plain synchronous object parameter and inferred borrowed result | verified | [Parameter and result checks](share-signatures.py) and [copy-hook counts](frame-reader/real_programs.py). Sharing modules infer eligible object borrows. Copy modules require an explicit view. Construction, copying and transfer produce owned results. Routines and consuming parameters keep their own contracts. |
| Bodyless native functions, retaining/reentrant callbacks, callback handoff to another thread | documented restriction | [Negative interface cases](frame-reader/exit_contracts.py). Clyth checks a body or bound module; an ABI alone gives no guarantee. |
| Arbitrary element destructors inside a destructive visitor, or arbitrary constructors during indexed managed replacement | documented restriction | [Managed and hook checks](frame-reader/managed_exit_contracts.py). The compiler needs the effect on each child and exceptional exit before admitting these operations. |
| Scalar-returning visitor that keeps an incoming element. The body verifier currently handles a first literal-index borrow from one compatible record vector, direct field reads, size queries and checked branches, calls and exits. | documented restriction | [Verified interface and no-loose-source consumers](frame-reader/borrowed_visitor.py). More general function bodies require further effect inference. |
| Transfer through unknown slots inside handlers that also restructure either collection | documented restriction | [Local transfer limit](frame-reader/transfer_exit_contracts.py). A general join needs membership and temporary ownership for each exception predecessor. |
| Branch-local destructors and a handler reached before or after factory assignment | verified | [Exit proof](exit-proof.py) checks the objects that are alive at handler entry, the writes that reach them and the cleanup order. |
| Loop-local records, captured state and independent conditional selection | verified | [Loop exits](loop-callback.py), [captures](loop-captures.py) and [bounded selections](bounded-ownership.py). The last suite separately rejects unsupported copy-mode lifetime extension. |
| Scoped arena placement, surviving aliases, growth, nested projected views, reuse, failure and cleanup | verified | [Optional target checks](scoped-store.py). Six runnable cases and seven expected rejections run with implicit sharing and both explicit copy-mode borrow forms. |
| Changing the selected arena or resetting from a nested branch | documented restriction | The current placement rule requires a same-pool named selection and reset in the lexical owner's scope. |
| Unbounded indirect call graphs, unrestricted alias transfer across threads, every combination of generic user-defined copy/destruction | untested | The checked synchronous and lexical contracts do not establish these broader guarantees. |

## Reading a callback contract

In the following declaration, `visit` can change scalar fields and may clear the vector. On a `Stopped` exception every pre-call element must remain live. Returning normally gives the caller no such guarantee.

```clyth
void gate(view<Vector<Sample>> rows,
          void(may_clear view<Vector<Sample>>) preserves_on(Stopped) visit) {
    visit(rows);
}
```

If a callback clears `rows` and then raises `Stopped`, Kite rejects that target. If a callback raises `Stopped` before clearing, the handler may read a view held across the call. A catch covering both preserving and destructive exits must be safe for both. A trusted native implementation would have to cover all actual aliases, retention, reentry and effects on each exit. The ordinary compiler gives bodyless code no such certificate.

## Reproduction

From the compiler checkout, run the architecture suite with two clean v1.1.0 self-host generations. The last output line names its build directory. Use that directory for the exact Stage 3 SDK in the remaining checks.

```sh
python3 -Bu compiler/development/architecture/build.py --self-host
# Set BUILD to the final directory printed above.
SDK="$BUILD/selfhost-generation-3"
# The branch-pairs check also needs LLVM opt and GNU objcopy.
python3 -B compiler/development/architecture/frame-reader/branch-pairs.py "$SDK/bin/clythc" "$BUILD/branch-pairs"
python3 -Bu compiler/development/architecture/frame-reader/real_programs.py "$SDK" "$BUILD/real-programs"
python3 -Bu compiler/development/architecture/http-semantics.py "$SDK" --work "$BUILD/http" --prepare-only
python3 -Bu compiler/development/architecture/http-semantics.py "$SDK" --work "$BUILD/http" --run-only
python3 -B tests/release/publication/check-frozen-inputs.py
```

The HTTP check requires the pinned official package source archives and permission to listen on loopback. The architecture suite runs the file reader and both callback suites. Its starting compiler is the checksum-verified V1.0.0 SDK. The scope of this evidence is the v1.1.0 x86-64 Linux build.

## Release checks

The [nested exit driver](frame-reader/nested_exit_paths.py) checks 150 cases against independently specified results or expected compiler errors. Six of those require the diagnostic to identify the direct branch that released the owner before throwing. Additional machine-code comparisons use a direct owner read as the control for implicit sharing, short view and full view. The [project and editor checks](workloads/editor-borrows.py) require all three source locations for an expired indexed borrow, including in an unsaved module with a project override.

An alternative Map implementation exposed a different source of wrong program results. A membership test followed by a lookup read key 7 in place of value 131 when the alternative used a biased lookup token. Both module modes used the same optimizer. The [provider test](stdlib-package/provider-abi-check.py) checks its correction through ordinary builds and separately compiled modules. An unqualified private representation uses its provider's methods.

## How Kite chooses cleanup for loop assignments

Consider two names that may keep objects created in different iterations. In a sharing module, the second iteration below changes only `left`. Its unused `y` must be destroyed on the way back to the loop header. The previous `right` must survive.

```clyth
struct Box { int32 n; }

int32 main() {
    Box a = new Box();
    Box b = new Box();
    a.n = 1;
    b.n = 2;
    Box left = a;
    Box right = b;
    int32 i = 0;
    while (i < 3) {
        i = i + 1;
        Box x = new Box();
        x.n = left.n + 2;
        Box y = new Box();
        y.n = right.n + 2;
        left = x;
        if (i == 2) { continue; }
        right = y;
    }
    if (left.n != 7 || right.n != 6) { return 1; }
    return 0;
}
```

The two values progress from `(1, 2)` to `(3, 4)`, `(5, 4)`, then `(7, 6)`. The [tests](bounded-ownership.py) repeat this with explicit borrows, attach destructors, and check the actual destruction sequence. A second test gives every allocation a unique ID so a missed cleanup and a duplicate cleanup cannot cancel each other out.

The following order describes the decisions for these local loop cases. The compiler recognizes eligible forms before emitting the loop. It never retries an unsafe read at runtime.

1. Keep the ordinary LAEC-OG result when existing owners cover all uses.
2. Extend local storage when a surviving binding can be tied to a fresh object. The seed object still belongs to its original owner.
3. Place cleanup on known control-flow edges when the objects change together. The existing grouped loop path handles a final assignment sequence.
4. For independent assignments, give each selection a fixed set of possible addresses. Construct in an unused slot before changing the selection. Release the previous promoted object at assignment. Clean up an unselected temporary on its normal or exceptional exit. At scope exit, release remaining selections in reverse cleanup-slot order, then the original owners.
5. If several bindings can retain different generations of the same construction, use a bounded lexical region when the count and destruction rules allow it. The current proof accepts a directly initialized zero-based `int32` counter with one unit increment, a literal upper bound of 1 through 64, and scalar-only records without cleanup hooks. It budgets at most 512 scalar field slots, counting each possible destination conservatively. Each iteration uses a distinct address. The region ends with the function frame.
6. Reject a use for which Kite cannot establish a live backing and a unique cleanup obligation. A region does not revive a cleared element, extend a reference beyond the function, or justify delaying a custom destructor.

The [lowering](../../frontend/loop_ranges.clyth) covers fresh, directly declared records in a function-level loop, including directly nested loops with a common innermost body. The compiler can also combine mutually exclusive assignments to one name. An unknown iteration count is fine for independent selections. The overlapping-generation region needs a proved bound. Owned child fields, deferred callbacks, arbitrary repeated writes to one selection, and unrestricted global retention are outside this rule.

The generated program can compare addresses and select cleanup paths. Those operations cost time. It never scans references or checks whether a borrow is valid at a read. The [benchmark](bounded-ownership-benchmark.py) compares these operations with hand-written scalar updates and equivalent destruction effects. Run it separately from correctness checks to keep other builds out of the timing interval.

## Copy by default and borrowed fields

New projects, omitted settings and standalone files select copying. An explicit project or module opt-in to sharing emits `CLY3302`. The mode belongs to the declaring module, including when it is imported by a caller using the other mode.

[Clearing an outer vector](vector-clear.py) checks the [expected results](vector-clear.cases) across five mode and spelling combinations. Run with `--audit` to check every accepting program with `clyth-memcheck` as well as its own destructor trace. A read through a saved element is independent of the continued existence of the vector object. A clearing path that throws contributes to the matching handler and to later statements only if that handler continues.

[Linked records](linked-views.py) includes separately compiled returns of a borrowed field whose type matches its receiver. A cycle of local views gets `CLY3303`. Missing initialization, an invalidated link and returning past a local lifetime remain errors. General recursive owning layouts, multiple outgoing links and destructors that follow a possibly expired link are outside this proof.

[Loop storage](bounded-ownership.py) covers the third-slot fallback for two independently selected scalar objects when a counted plan does not apply. Destruction timing, escapes and additional live roots still constrain that fallback.
