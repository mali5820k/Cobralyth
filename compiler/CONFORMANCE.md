# Self-hosted compiler conformance

Run `./build_bootstrapped_binary.sh` from the project root. The build runs the
seed's bootstrap tests, compares the two self-hosted generations, exercises the
installed CLI and its native modules, and runs cleanup fault injection. Each
run records its commands, diagnostics and generation hashes in its
`.build/clean-bootstrap/chain-*/receipt.json` and accompanying logs.
`--verify-source-only` repeats this in an isolated checkout.

## Managed construction

Use `new T(args)` to construct a managed owner explicitly. An empty declaration
can receive a factory result, copy or transfer later. Reading the binding before
it owns a value is rejected. The public profile also accepts counted string
literals and bracket literals for integer vectors. Record constructors accept scalar, borrowed and declared consuming arguments. Owned-field initialization must establish a single successful transfer.

Kite records storage per construction site and fixes its placement after
seeing the function's ownership commits. The construction fixture uses a
local and an adopted Point in the same function. The LLVM gate requires
one Point frame slot and one stable allocation. Failure tests exercise argument
evaluation before native acquisition, cleanup of initialized fields after a
constructor fails, and partial vector literal cleanup. The already-built
native provider tests still verify the release address across transfers.

## Values, views and transfers

| Operation | Behavior exercised through the public compiler |
|---|---|
| Assign a Copyable record | Invokes the type's independent copy operation. Generic records can implement the same contract. An owned vector field has independent storage in the copy. |
| Call a shallow copy method | The result may refer to the original external backing through a declared view field. That backing must remain live wherever the field is used. |
| Return a view | The compiler checks possible backing origins through calls, including borrowed fields, container elements and module globals. It rejects local escape and use after destruction. |
| Remove an element | `transfer(i)` checks the actual length, moves out the selected allocation and shifts the remaining entries in order. A view can survive a successful ownership transfer. |
| Push a named owner | The destination acquires ownership on successful insertion. A failed insertion leaves the named source responsible for cleanup. For `dest.push(src.transfer(i))`, removal has already committed. If insertion fails, unwinding destroys the temporary. |
| Release a native resource | A trusted type carries its statically selected release operation. A native provider test checks that the original address reaches release across a separately compiled call. |

A successful runtime-indexed removal from an exclusive directory separates the
selected allocation from every allocation that remains. The verifier propagates
that fact to aliases of the result. Clearing the directory can therefore leave
a view of the selected owner alive. Joining alternatives keeps only the facts
common to every origin. A directory of views may contain the same address
twice, so removal from it supplies no such guarantee.

The generation tests compare LLVM for each positive ownership fixture. Allocation
fault injection checks partial initialization and reverse cleanup, including
failure partway through copying a directory. Representative fixtures are in
`tests/conformance/{generic-copy,field-adoption,captured-copy,dynamic-order,dynamic-reinsert}.clyth`.

## Compile a module and its client

From the repository root:

```sh
mkdir -p .build/module-example
dist/clythc build-module tests/conformance/modules/boxes.clyth \
  --name boxes -o .build/module-example/boxes.cmod
dist/clythc build tests/conformance/modules/client.clyth \
  --module boxes=.build/module-example/boxes.cmod \
  --emit-llvm .build/module-example/client.ll -o .build/module-example/client
.build/module-example/client
```

A module contains its native object and the source interface needed for layouts,
borrow checking and generic specialization. The client links external concrete
functions from the object's defining module. Bind transitive modules before their
dependents. The driver checks compiler/native ABI identity, payload digests
and the dependency revisions recorded at module build time. Treat a supplied
native module as trusted executable input. The driver requires system binutils.

## Current limits

The implemented protocol surface includes Copyable, Indexable, membership queries and sequence traversal. Generic calls use explicit
type arguments. Owned directories support stable managed elements and borrowed
views of those elements; the dense scalar vector implementation uses int32.
The verifier conservatively rejects some branch-dependent transfers, nested
records of stored views, directory-valued fields, and replacements through
ambiguous owners. Native failure edges unwind owned values. Unrestricted callbacks, the historical module catalog
and arbitrary foreign declarations require additional implementation. Native
ownership operations require a trusted contract.

Self-host convergence establishes that the compiler reproduces itself. The
shipped conformance gate and historical application compatibility are distinct
measurements. Validate a frozen application's public build and behavior before
using it to measure this implementation.

## Native Clythroutines

A routine runs on one native pthread. Arguments are evaluated before launch. Self-contained records, managed directories, dense values, counted strings, integers and booleans can cross the launch boundary. The handle owns completion. A successful `join()` yields its result once, including owned results, or completes a void routine. Dropping an unobserved handle joins it and destroys any unclaimed result. An indexed handle in an owning directory checks consumption on the selected frame. A separately compiled provider receives the same worker-effect checks.

```clyth
clythroutine triple(int32 value) -> int32 { return 3*value; }
int32 main() {
    Routine<int32> task=run triple(14);
    Routine<int32> moved=task.transfer();
    return moved.join()-42;
}
```

Declared nested routines use their own local environment. Terminal `run as` stages arguments and joins outgoing children before forwarding execution on the current native thread. A worker may borrow a named dense owner or a plain record of scalar fields until its proven join. Independent parent scalar arithmetic may run during the loan. A parent operation that can race the worker, an escaping borrow, a mutable global or access through an unchecked callback fails admission. Arbitrary captures and thread-affine arguments remain restricted. Both explicit and scope-exit joins propagate the original worker exception. [Positive and negative examples](../tests/conformance/routine-arguments.clyth) · [Required exception behavior](../tests/release/requirements/README.md)

## Exception handlers and iteration

Exception declarations form nominal categories. Raise a concrete leaf and catch it by its declared type, ancestor or universal category. The first matching handler receives the counted identity and message. A handled failure destroys owners introduced in the exited scopes. Enclosing owners remain available. The same rule applies to allocation failure and a worker exception observed by its parent. Exceptions can cross a separately compiled Clyth module.

Membership uses a receiver query such as `contains_key` or `contains`. A `for (element in source)` evaluates the source once, traversing a sequence or calling its `values()` projection. Explicit projections such as `entries()` select different elements. Invalidating a borrowed element during its use is a compile-time error. [JSON examples](../tests/release/requirements/json-iteration.clyth) · [User-defined container](../tests/conformance/iteration-protocol.clyth)

Run `./build_bootstrapped_binary.sh` to verify both generations and select the pinned public SDK. Inspect it with `dist/clythc --metadata` and `dist/clythc --print-identity`.
