# Standard library and compiler responsibilities

The selected target contains the executable Clyth source for Map, Set, List and their storage algorithms. The compiler specializes that source for each concrete type. It supplies the primitive operations used to express storage, copies and destruction. The independent standard-library repository contains twenty-one source modules.

| Component | In the selected Clyth standard library | In the compiler or runtime |
|---|---|---|
| Map and Set | Public generic records, grouped control bytes, probing, payload layout, hashing policy, slot selection, update, erasure, growth, enumeration, independent clone, ordinary copy hooks and partial-row rollback | Typed raw-span access, alignment and type widths, bit and SIMD operations, concrete copy/drop/transfer of an owned value and allocator ABI. Kite can reuse a lookup for a qualified representation. |
| List | Generic record, ordering, traversal, insertion, removal and element ownership policy | Node allocation, link slots and typed value copy/destruction |
| Vector and array | Generic Clyth methods for search, append, clear and related operations. Sorting is implemented in library source. | Dense versus owned-element storage, built-in descriptor layout, indexing, growth, range checks, array syntax, transfer of an element and destruction of live elements |
| Strings | Native Clyth string and hashing operations in the selected prelude | Built-in string representation, literals, primitive slicing, copy/cleanup, and memory lowering |
| Native resource owners | Ordinary record field declarations, constructors and cleanup for the trusted resource types | Checking acquisition/release pairs, ownership initialization and cleanup if a later acquisition throws. The musl platform object implements OS calls. |

The declarations in the target use ordinary `struct`. `intrinsic_struct` is rejected by the rev2 frontend in both application and approved target source. Private operation names beginning with `intrinsic_` still appear in these records. A library author needs target approval to use raw storage, native resource registration and type-specific ownership operations. User records receive ordinary checking and optimization without that approval. The frozen V1 bootstrap source continues to use its original compiler and prelude.

## Two independent implementations

`collections-check.py` builds and installs an alternate from a copy of the standalone library. The alternate uses a linear scan over live rows for built-in integer keys with plain values, uses scalar Clyth control-byte comparison, and gives its private store a different name. Both providers retain the public Map and Set API, qualified ownership/cleanup code, licenses and native ABI. The linear search is a correctness and selectability control. The default provider retains its grouped search.

The fixture builds seven original conformance programs for both providers. It separately checks assignment and explicit independent copying in both module modes. Changing an entry returned by `Map.get` preserves the stored value, while `transfer` removes it and transfers ownership. A separate observed build fails each of 39 descriptor allocations and each of 16 owned-resource acquisitions in the managed key/value clone workload. It checks acquired and released resource counts and the absence of outstanding allocations.

`collection-codegen.py` runs the original identifier-indexer, an application with lazy insertion and side effects, and a custom hash/equality counter using the V1, default rev2 and alternate compilers/targets. It checks the output and ABI and examines the calls in the LLVM of the application functions. The ordinary custom hook case must evaluate each original hash/equality twice, including on a successful lookup. The reference provider uses its own methods. The bundled provider can reuse a row for the proven pure built-in query.

## Private row representation

Public type compatibility does not determine what a library's private lookup token represents. One alternate returned the address of the key field as its token and converted it back to the row base before reading the value. With key 7 and mapped value 131, a direct read returned 131. A conditional read returned 7 under the old name-only optimization.

The driver now verifies the selected prelude payload and derives the row optimization capability from the approved implementation digest. It supplies that decision to the private frontend on every invocation, including diagnostic replays. A different prelude receives ordinary calls even if it retains the private names, signatures and package version or copies the optimization metadata. The frontend defaults to the general path when that driver option is absent. An application never checks which backend is active at runtime. A compatible native-only replacement can reuse compiled interfaces because the row operations come from the same verified Clyth source.

The hash gate is intentionally limited to the representation actually qualified for this compiler. To extend it to another target, establish the lookup token's decoded value type and address, prove that hash/equality and repeated lookup can be observed only in the permitted ways, and prove insertion's lazy evaluation, replacement, throw and cleanup semantics. This requirement applies to the fused shortcut. A new implementation already works through its public methods.

The generic forwarding optimization in `compiler/selfhost/delegates.clyth` is independent of this private row convention. It verifies a method's concrete forwarding body, evaluates all arguments first and then projects the receiver's actual child. Methods with extra observable statements retain their own bodies. This works for independently written ordinary records. The frozen `projected-delegate.clyth` and `projected-delegate-failure.clyth` fixtures exercise mutable arguments and exceptions.

## Remaining Vector boundary

The parser reserves `Vector`, `vector` and `array` for the built-in storage machinery. Replacing those declarations with another spelling alone would leave their element adoption, invalidation, transfer and failure behavior unresolved. The independent `managed-sequence` experiment implements a source-level generic record wrapping the owned storage. It proves projected views and transactional insertion and clearing for its supported cases. It still needs the built-in storage backend. User-defined destructors, arbitrary indexed replacement and removal, mixed element representations, and the full self-hosted Vector workload require further work before such a wrapper can take over the public Vector type.

## Implementation credits

The target's `src/collections/buckets.clyth`, `ExternalLicenses.json`, `UPSTREAM_PROVENANCE.md` and adjacent license files describe the CC/Verstable payload lineage, Boost.Unordered grouped layout and operations, unordered_dense scalar hashing and wyhash lineage, RapidHash primitives and original Clyth managed storage. The driver capability check and compiler ownership proofs are original Clyth engineering. The former `intrinsic_struct` declaration and the private storage operations do not change the licensing of the implementation they support.
