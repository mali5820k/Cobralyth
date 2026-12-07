# yyjson_clyth intended V1 surface audit

**V1 intended native functional surface: COMPLETE, with the explicit native API/allocator/diagnostic differences below.** Numeric performance remains open; this status is not a universal C-parity or full C-ABI claim.

Pinned upstream: yyjson 0.12.0, revision 8b4a38dc994a110abaec8a400615567bd996105f, MIT (YaoYuan and contributors). Source algorithms and tables are attributed in PROVENANCE.md. Clyth-specific issues belong to Clyth.

| Area | Native representation / coverage |
|---|---|
| Reader and DOM | Bounded native byte reader; contiguous two-word immutable tape; parent offsets; strict and optional modes; logical string lengths, embedded zero, UTF-8 |
| Numbers | Signed/unsigned limits, raw/bignum fallback, overflow/underflow, signed zero, cached-power/diy-fp plus exact bigint boundary resolution |
| Formatter | Native Schubfach shortest binary64, float32 mode, fixed precision 1–15, per-value and writer options; direct reserved-output numeric emission |
| Reader flags | INSITU byte input, STOP_WHEN_DONE, trailing commas, comments, Inf/NaN, raw, invalid Unicode, bignum raw, BOM, extended numbers/escapes/whitespace, single quotes, unquoted keys and JSON5 combination |
| Writer flags | Pretty (4/2 spaces), Unicode/slash escaping, Inf/NaN, nonfinite-as-null, invalid Unicode, final newline, float modes |
| Mutable values | Three-word circular-list records; scalar replacement; append/prepend/insert/remove/range/rotate/clear; duplicate-key add/put/remove; cloning and iterator removal |
| Utilities | JSON Pointer get/add/set/replace/remove, parent creation, JSON Patch, Merge Patch and deep equality; duplicate-key behavior compared with upstream |
| Allocators | Context/malloc/realloc/free callbacks for payloads; fixed pool and reusable dynamic allocator algorithms; failure injection, coalescing, reuse, resize preservation, deterministic document/writer cleanup |
| Incremental | Fixed backing-buffer exposure API and bounded chunk adapter; persistent parser/token state; no whole-document reparse; direct upstream completion-exposure oracle |
| Publication/lifetime | Thread/Promise and four-worker ThreadPool managed JSON publication, producer completion before retrieval, allocation interception |

## Intentional native API differences

This is a functional native port, not a binary-compatible implementation of every C function/macro spelling. JSONModel/JSONValue replace public C pointer structs; strings carry logical length. Typed array/object convenience constructors map to native append/set/clone operations. MECC controls document lifetime, so C `doc_free` calls become deterministic owner cleanup. C FILE* read/write entry points are composed through native file/reader and string-output APIs rather than exposed as the primary public API. Native exceptions report invalid operations where the public wrapper already uses that convention.

Custom allocators control input copies, value tapes, mutable text storage, incremental backing and writer output. Managed wrapper objects, returned intrinsic strings and traversal scratch use the Clyth runtime. This does not promise total isolation from the runtime heap. Pool buffers are explicitly borrowed; allocator callbacks are not thread-safe unless the caller makes them so. The dynamic allocator uses libc only for allocating/freeing its chunks, not for parsing or numeric conversion.

Four cached-power arrays have process lifetime: 8 allocations / 11608 bytes including headers. Exact allocation origins and stable per-round accounting distinguish these from document leaks.

The chunk adapter retains DOM backing up to its configured limit; it is resumable, not constant-memory SAX. Nonstandard read flags are ignored by the low-level incremental API as upstream does. The unknown-total chunk adapter waits at root numeric boundaries until a delimiter or finalization; the fixed-total API matches upstream's early completion exposure. Error acceptance is differential-tested; exact English messages and every error-position/error-code spelling are not claimed identical.

## Explicit limits

The Unicode-aware `yyjson_locate_pos` behavior is exposed as `yy_locate_position`; 28622 byte positions are compared with upstream. Byte-for-byte C diagnostic structs are not exposed. No C ABI compatibility is claimed. Native generic API equivalents cover the requested parser, writer, mutable and allocator functionality; callers needing upstream C ABI helpers can use the reference/provider tooling.

New number-heavy workloads still have a substantial native-versus-C gap. Direct emission and strict integer accumulation reduce it; generated code still contains conservative pointer/estate and exception transitions and the scalar multi-limb translation costs more than upstream native wide arithmetic. No unsafe LLVM facts or new compiler optimization was added to hide this. The 100 MB raw-profile gate must be considered separately from numeric-conversion workloads.

Current validation/completion status is in STATUS.md and machine-readable results. This audit alone is not a final release approval.
