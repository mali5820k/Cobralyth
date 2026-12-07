# Production library in the bootstrap profile

The public compiler embeds its version of the Clyth prelude. The native
implementation in `platform.c` is built with Zig after Stage 1 links. The
Go seed can emit and link the compiler without that object.

| Facility | Contract |
|---|---|
| `rapidHash(string)` | Full unsigned 64-bit RapidHash v4 over counted bytes, including embedded NUL. The embedded Clyth implementation is checked against the pinned upstream header. |
| `writeFile(path, bytes)` | Writes binary data and closes the file on return or failure. Paths containing NUL are rejected. |
| `readFile(path, view<vector<int32>> destination)` | Reads bytes as integers in 0–255. Commits the replacement after the complete read and successful close. |
| `parallelMap(view<vector<int32>>, int32(int32), jobs)` | Runs scalar callbacks on native joinable pthreads. Each worker reads immutable input and writes a disjoint output range. The caller commits in index order after every worker joins successfully. |
| `NativeCell`, `NativeCellPair` | Compiler-owned examples of native owners with verified cleanup and partial initialization. |
| `DMABuffer` | Platform interoperability contract. Supply an authorized provider of `acquireDMARegion` and `releaseDMARegion` with `--link-object FILE` when a program uses it. |

The worker verifier checks transitive effects across forward and recursive
calls. It admits scalar workers with private state, and rejects access to
mutable globals and native calls with unverified cross-thread effects. Worker
errors propagate after all threads join. The production fixture uses four
workers. The DMA conformance provider verifies the address passed to release
on the CPU. Hardware DMA requires a platform provider.

Integer vectors use checked native indexing. Managed-element directories retain
the address of each element across growth and ordered removal. A runtime-selected
transfer removes one element after its bounds check succeeds. Containers of
views preserve the backing lifetime obligation without acquiring ownership.
See [compiler conformance](../CONFORMANCE.md) for the supported element types,
copy behavior and failure coverage.

### V1.0.0 ecosystem migration

The production build reads `sources.txt` in order and embeds those Clyth sources in the compiler. The native Clyth collections and RapidHash implementation are available without imports.

| Spelling | Supported contract |
|---|---|
| `Vector<T>`, `vector<T>` | Contiguous primitive elements or counted string values. Checked indexing, independent copy, ordered indexed transfer, reserve, resize, and overlap-safe range copy. Managed element vectors use the existing stable-object directory and its ownership rules. |
| `array<T>` | Fixed-length primitive, counted-string, or independently owned record elements. Record construction unwinds its initialized prefix. Arrays support checked indexing, independent copying and element views. |
| `List<T>` | CC-style doubly linked nodes. Scalar and string lists support append, insertion, removal, splice and synchronous reduction. Managed records use explicit independent copies on insertion, indexed ownership transfer, splice and deterministic destruction. |
| `Map<K,V>`, `Set<T>` | Boost-derived groups of 15 entries, byte fingerprints, overflow filtering, and quadratic group probes. Integer keys use a folded product, and counted-string keys use RapidHash. Record keys use their declared Hashable and Equalable methods with equality checked on collisions. Scalar and string payloads support direct reduction. Copyable record map payloads support independent copy insertion, lookup and ownership extraction by key. |
| `string` | Counted byte strings support indexing, concatenation, slicing, repetition, independent mutation, conversion to packed bytes and little-endian word reads. Embedded zero and high bytes are significant. |
| `FileStream`, `readBytes`, `writeBytes` | Scoped POSIX stream ownership, byte-range reads and writes, explicit close with error reporting, and whole-file operations. |
| `TcpSocket`, `PosixPoller` | Linux loopback TCP and epoll with scoped exclusive descriptors, checked byte ranges, scatter/gather sends and 64-bit event tokens. |
| `PosixThread` | A joinable native thread owns its handle. Worker callbacks use verified scalar input/output. Scope cleanup joins an outstanding task. |

Map and Set use one allocation for scalar and string rows. Specializations with managed record keys or values use separate control and payload allocations so the payload can be cloned in forward order. Growth stages a new layout and transfers the published rows after placement succeeds. A fieldwise container copy preserves the table layout and independently acquires owned children. A completed-row boundary makes partial initialization safe during unwinding. Custom copy hooks use individual insertion and ownership commits. Set caches a user-defined hash unless Kite verifies that the hash is recoverable from an immutable copied field. A private, fieldwise-copied key or mapped value up to 16 bytes can reside in its bucket. An observable object keeps a stable descriptor. The same module contract selects the layout in producing and consuming compilation units.

The home tag combines the home bit with the hash fragment. A successful lookup compares the selected key and reads the corresponding row. A missing scalar or string mapping exposes its immutable default. A missing managed value takes the checked diagnostic path. Mutating a returned string leaves the mapping independent. The relocation probe in `benchmarks/harness/matched` counts allocations during rehash and independent copies separately.

The dense descriptor supports up to 2,147,483,647 elements. Copied record keys must preserve equality and produce identical hashes for equal keys. Managed linked-list and map insertion use `appendCopy` / `insertCopy` and `putCopy`. General consuming insertion into these two containers remains open. The public module harness under `packages/native` exercises filesystem, threading and the migrated H2O components.

## Sorting arrays and Vectors

`sortInt32<array<int32>>(values)` and `sortInt32<Vector<int32>>(values)`
sort signed integers in place. Both handle the full signed range. The radix
path allocates its scratch space before changing the input.

Use `stableSort<C,P>(values, policy)` for plain or string elements. The
policy's `less(left,right)` defines a strict weak ordering and must preserve
the input while comparing. For managed records, compute the permutation and
commit it through the owning local:

~~~clyth
array<int32> order = stableSortOrder<array<Row>,RankOrder>(rows, rank);
rows.applyOrder(order);
~~~

Each output slot receives the original element at the corresponding index.
Equal elements retain their order. A comparator exception, invalid permutation,
or failed staging allocation leaves the original order intact. A view of a
managed record continues to refer to that record across the reorder.

## Explicit secret storage

`SecretBytes key = new SecretBytes(n);` constructs zero-initialized, fixed-size, non-copyable storage. `key.size()`, `key.get(i)` and `key.set(i, byte)` use checked bounds. A view borrows the live owner; `key.transfer()` transfers the owner. `key.erase()` overwrites every backing byte and retains the extent for reuse. Deterministic destruction wipes the backing before releasing it, including on exceptional exits. Empty buffers allocate no backing. `key.randomize()` fills it directly using musl's Linux entropy interface. An entropy failure clears the whole buffer before raising `SecretBytesError.EntropyUnavailable`.

Kite restricts the raw erase operation to trusted intrinsic methods and treats it as a memory mutation. LLVM receives a volatile zero fill only for the selected secret backing. Ordinary locals, Vectors, Map payloads, strings and JSON keep their standard cleanup. This contract covers the named buffer; values read into other variables, registers, swap, dumps or worker stacks have separate lifetimes. [LLVM memory intrinsic semantics](https://llvm.org/docs/LangRef.html#llvm-memset-intrinsics)

The release erasure gate in tests/ecosystem/security/qualify.py verifies ordinary executable identity and uses an allocation witness to inspect secret backing immediately before free, including worker unwinding and owner replacement. The H2O code-generation gate compares an optimized application object built by both SDKs. Neither test needs a network load generator. Importing a module can still emit its usual process-exit finalizer call even when none of its APIs are called.
