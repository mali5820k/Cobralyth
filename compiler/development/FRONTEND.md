# Working on the v1.1.0 compiler

Start at [main](../frontend/compiler.clyth). [sources.txt](../frontend/sources.txt) fixes the compilation order. These files form one Clyth module. The build starts from the original v1.0.0 compiler, rebuilds this frontend and requires the next two generations to agree on both IR and executable bytes.

## Following one example

Consider three statements in a copy-mode function.

```clyth
Row saved = view rows[0];
int32 value = saved.id;
rows.clear();
```

1. The [lexer](../frontend/lexer.clyth) records token kinds and source spans. [modules](../frontend/modules.clyth) keeps the declaring unit of a token. The unit's effective mode determines the meaning of an unannotated assignment. An explicit borrow has the same backing in both modes.
2. [symbols](../frontend/symbols.clyth) resolves the type. [specialize](../frontend/specialize.clyth) identifies the concrete application of a generic. [records](../frontend/records.clyth) verifies field layout. The inline size of a record must be finite before code generation.
3. The [parser](../frontend/parser.clyth) consumes the expression and lowers the index operation. The result is a storage site. [directory](../frontend/directory.clyth) links an element to its container. [lifetimes](../frontend/lifetimes.clyth) records the possible origins of `saved`. A temporary SSA register containing an address is insufficient to establish that the object is still live.
4. Loading `saved.id` produces an integer with an independent value. The old element can now be released if no reachable use still depends on it. [ownership](../frontend/ownership.clyth) ends the corresponding lifetimes and emits the cleanup the vector owes. A later read of `saved.id` would require a live origin and would fail with `CLY2101`.
5. [kite](../frontend/kite.clyth) maintains scalar facts within blocks. [places](../frontend/places.clyth) checks the operands used by the storage operations. [LLVM emission](../frontend/llvm.clyth) uses the verified addresses, values and branch edges. Inspect the actual output with `clythc emit-llvm main.clyth -o main.ll`. A bounds check, destructor call or branch choosing an address can remain. None counts borrowers.

## Reading the analysis tables

The frontend uses parallel arrays indexed by local, field, function, token or symbolic storage site. Keep the indices in their own domains. The same source site can execute many times inside a loop. A name that survives a join may refer to a different object on each incoming edge.

| Question | Start here | Invariant to keep |
|---|---|---|
| Which local owns the cleanup? | `findLocal` in [ownership](../frontend/ownership.clyth) and the cleanup functions in [parser](../frontend/parser.clyth) | A transfer changes who owes the drop. A borrow adds no drop. |
| Which object does a field point to? | `representedFieldAt` and `setCapture` in [captures](../frontend/captures.clyth) | A field definition has a target and a validity interval. Rebinding one field leaves independent fields alone. |
| Which field did a call return? | `inferResult` in [lifetimes](../frontend/lifetimes.clyth) and `callBacking` in [captures](../frontend/captures.clyth) | Translate the parameter and its projection back to the actual argument. A linked node and its successor can have identical types. |
| What survives a branch? | `mergeJoinBacking` and `joinBranchCleanup` in [parser](../frontend/parser.clyth) | Analyze both arms from the same starting state. Only continuing paths reach the next statement. Keep the owner slot distinct from an older view. |
| What survives a loop? | [loop_ranges](../frontend/loop_ranges.clyth), [directory](../frontend/directory.clyth) | A back-edge can reach the next iteration. A break can reach the exit. The initial condition can also bypass the body. |
| What survives an exception? | `recordThrow`, `suspendCaughtViews` and `finishCaughtViews` in [exceptions](../frontend/exceptions.clyth) | Check each handler against the relevant throw sites. Restore sibling state before the next handler. Never import a successful replacement onto its construction failure edge. |
| Can the callee keep or invalidate this value? | [effects](../frontend/effects.clyth), [constructors](../frontend/constructors.clyth), [routines](../frontend/routines.clyth) | A preserving guarantee must cover all aliases and the relevant exits. A worker loan lasts through its matching join. |

## Storage and generated code

[placement](../frontend/placement.clyth) records per-site storage decisions. [directory_shapes](../frontend/directory_shapes.clyth) checks whether local objects can share a reservation. [append_loops](../frontend/append_loops.clyth) checks whether the whole prefix can be initialized before publishing its length. A possible early exit can require ordinary incremental publication. [packed](../frontend/packed.clyth) and [managed_arrays](../frontend/managed_arrays.clyth) lower the resulting container operations.

[key_layout](../frontend/key_layout.clyth) and [probe](../frontend/probe.clyth) handle associative lookup. A change of hash, equality or key identity can invalidate a reuse decision. [copy_layout](../frontend/copy_layout.clyth), [ordinary_layout](../frontend/ordinary_layout.clyth) and [traversal](../frontend/traversal.clyth) choose equivalent layouts for eligible copies. Keep independent copies independent when optimizing.

[resources](../frontend/resources.clyth) checks trusted operations. [native_adapters](../frontend/native_adapters.clyth) and [net_adapters](../frontend/net_adapters.clyth) describe calls whose implementation cannot be inferred from a Clyth body. Compiling a C object into a static binary does not establish a retention contract.

## Reproduce a change

```sh
./build.sh
sdk="$PWD/dist/clyth-1.1.0"
checks=compiler/development/architecture
python3 -B "$checks/linked-views.py" "$sdk" .build/links
python3 -B "$checks/vector-clear.py" "$sdk" .build/clear --audit
python3 -B "$checks/check-release-examples.py" "$sdk/bin/clyth"
python3 -B "$checks/build.py"
python3 -B tests/release/publication/check-frozen-inputs.py
```

The first two drivers keep each source and its expected decision. For a failing lifetime test, inspect where the borrow was created, which operation ended it and which control-flow edges reach the read. For a cleanup test, compare the observed destructor sequence as well as the final value. Equal machine code across spellings cannot catch a mistake shared by every spelling.
