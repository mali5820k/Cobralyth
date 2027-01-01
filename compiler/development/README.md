# Clyth v1.1.0

## Build the entire SDK

Run `./build.sh` from the root with the [Linux prerequisites](../../README.md#build-the-complete-v110-sdk). The result in `dist/clyth-1.1.0/` is a relocatable development installation, ready to run. RPM, DEB and ARM64 packaging are separate release operations. See [copying and borrowing](../../README.md#copying-and-borrowing) and the [returned view examples](architecture/examples/returned-views/).

1. Check all 734 frozen inputs. Verify the v1.0.0 portable tool archive and the [desktop input](architecture/sdk-inputs/README.md).
2. Build the frozen host from source if missing. Check its compiler, frontend and library objects. Use that host to compile the current frontend, then compare the Stage 2 and 3 results.
3. Build a temporary local package client from source. Use it in a disposable store to reconstruct source objects, notices, dependency locks and the target library. This does not contact the public registry.
4. Build the SDK with the verified compiler, all standard modules, the final HTTPS-capable package manager, CDB and editor tools. Run a generated project and the HTTP module test, verify the payload and recheck frozen inputs before installing the result. Choose an unused `--out PATH` to keep a separate build. An existing SDK must match its file inventory before replacement.

```sh
./build.sh --offline
./build.sh --offline --out .build/with-local-library
```

The first command needs `.build/sdk/downloads/clyth-1.0.0-linux-x86_64.tar.gz`. Copy that exact archive before the first build on an offline machine. Both commands compile [the bundled library](../../clyth-stdlib/README.md) from this checkout. Edit `clyth-stdlib/core/src/` or `clyth-stdlib/modules/` and rebuild. The second command keeps the result in a separate directory. See [library verification](../../clyth-stdlib/RELEASING.md) before packaging.

For just the development compiler after the host exists, run `python3 -B compiler/development/architecture/build.py --self-host`. Its last line gives the build directory. Use `selfhost-generation-3/bin/clythc` inside it.

## Build inputs and compiler identity

Use a matching Linux x86-64 v1.0.0 host, Python 3.11 or later, Bash, GNU patch, Make, Perl, Go, binutils, LLVM tools including `opt` and `ld.lld`, and the pinned Zig toolchain. Edit the [current compiler](../frontend/). The build reads these Clyth files directly in the order given by [sources.txt](../frontend/sources.txt). The frozen `compiler/selfhost/` tree builds the host used for the first generation. The architecture directory houses build tools, SDK adapters, target-library preparation and regression tests. The default target includes [text stream helpers](architecture/text-streams.patch) for whole files and open streams. The self-hosted compiler directory contains `bootstrap-receipt.json`, including a digest for every compiler unit and the source order. Compare the two records in `selfhost-generations.json` for native and LLVM convergence.

The build output is a development compiler. The [SDK staging tool](architecture/stage-sdk.py) separately combines it with the portable toolchain, versioned stdlib, compiled modules, CLI, editor tools and debugger. Rebuild imported modules when changing compiler identity.

The architecture suite exercises the [optional MemoryArena target](architecture/scoped-store.py) in a temporary SDK copy. The normal SDK retains its existing target. To repeat those checks, set `BUILD` to the directory the architecture command printed and run the following from the repository root.

```sh
python3 -B compiler/development/architecture/scoped-store.py \
  "$BUILD/selfhost-generation-3" "$BUILD/scoped-store-recheck"
```

## Building the ARM64 Linux command-line SDK

The portable ARM64 archive runs on 64-bit Linux. Extract it and add its `bin` to your PATH. It does not need QEMU on an ARM64 machine. Install Bash, Python 3, coreutils, grep, sed, awk, findutils, file and binutils. For debug builds also provide `llvm-as`, `opt` and `llvm-objcopy` from LLVM 20. Build with `clyth build --debug main.clyth -o app` and run `cdb run ./app`. The x86-64 desktop and optimized symbol commands are separate from the ARM64 CLI.

The x86-64 build can produce both SDKs in one invocation. In addition to the host prerequisites install `qemu-aarch64-static` and `llvm-objcopy`. Use the Zig 0.16.0 Linux ARM64 archive. The driver verifies the SHA-256 digest and uses the same in-tree library sources for both architectures.

```sh
set -eu
A="$PWD/compiler/development/architecture"
ARM="$PWD/.build/sdk-arm64"
./build.sh --arm64-zig zig-aarch64-linux-0.16.0.tar.xz \
    --arm64-out "$ARM/staged/clyth-1.1.0"
python3 -B "$A/cross-aarch64.py" --host-sdk dist/clyth-1.1.0 \
    --target-sdk "$ARM/staged/clyth-1.1.0" main.clyth -o app-arm64
qemu-aarch64-static ./app-arm64
```

Use a fresh ARM64 destination. The cross-build helper is for standalone source and SDK imports. For a Raspberry Pi 4, verify that `uname -m` on the board reports `aarch64`. Copy the executable to the board and run it there. The [OpenSSL checks](architecture/openssl/README.md) also cover the ARM32 adapter separately.

The ARM frontend executes under user-mode emulation for two generations. Zig links each generation on the host. Staging restores the native driver, installs ARM tools and rejects escaping links or non-ARM ELF files. The installer checks the inventory, the common compiler source and module identities, and convergence before packaging. Pass `--arm64 "$ARM/staged/clyth-1.1.0"` alongside the x86-64 `--prefix` to `build-distributions.py`.

### Test an extracted archive

Use the full system emulator only for qualification on another CPU. Set `KERNEL` to an uncompressed ARM64 Linux Image with virt, PL011, initramfs, devtmpfs and devpts support. Use a dedicated unpacked ARM64 Alpine root at `ALPINE_ROOT`, without mounted filesystems, private files or an installed SDK. The reference environment used Alpine 3.22, Linux 6.12.123-0-virt, BusyBox with /bin/sh, bash, binutils, coreutils, file, findutils, gawk, grep, gzip, llvm20, python3, sed and tar. The host also needs GNU cpio and coreutils. Set `QEMU_ARM64` if the executable is outside PATH. No virtual disk, network adapter or host share is attached.

```sh
bash "$A/workloads/arm-sdk-run.sh" "$KERNEL" "$ALPINE_ROOT" "$ARM/staged/clyth-1.1.0" "$ARM/guest"
```

The guest starts in a fresh home. It checks the language server handshake, creates and builds a project, exercises imported modules, then debugs arrays and nested containers. The script requires a successful final marker and clean guest exit. Keep `console.log` and `inputs.sha256`. CPU emulation verifies behaviour, not performance on a physical board.

## Package a release

Run this from the repository root with the built SDK, GNU tar, gzip, `dpkg-deb` and `rpmbuild`. Use an unused output directory. Omit the `--arm64` line for an x86-64-only build.

```sh
python3 -B compiler/development/architecture/build-distributions.py \
    --prefix dist/clyth-1.1.0 \
    --arm64 .build/sdk-arm64/staged/clyth-1.1.0 \
    --out artifacts
(cd artifacts && sha256sum --strict -c SHA256SUMS)
```

The directory contains the packages, source archive, editor downloads, standalone CDB files and their notices. The manifest records file sizes and SHA-256 hashes. The checksum list covers the manifest and every download. Keep these generated files out of Git.

## Earlier development SDK

Both SDKs build the same canonical self-hosted Clyth source, compiler-owned prelude and pthread adapter. The separate development launcher identifies its build in the version banner. The public compiler is selected only by the pinned production build.

```sh
./build_bootstrapped_binary.sh --development
./build_bootstrapped_binary.sh --verify-development-source-only
cli="$PWD/dist/releases/$(cat compiler/development/release.txt)/bin/clythc"
"$cli" --metadata
python3 -B scripts/verify-release.py --development
```

The release receipt identifies the two packages and their predecessors. [Qualification](../../tests/release/v1-language-qualification.json) · [Language coverage](../CONFORMANCE.md)

## Target library and storage experiments

Run `python3 -B compiler/development/architecture/build.py` from a checkout with the qualified SDK at `dist/clythc`. It uses the SDK's musl toolchain and GNU patch, builds a separate v1.1.0 frontend under `.build/architecture/` and prints the qualification directory. The qualified compiler and its inputs remain in place.

The v1.1.0 driver selects the versioned target library under `targets/stdlib/1.1.0/`. It also accepts `--target-library PATH` for an operator-approved manifest. The bundle is built from the stdlib sources and native runtime sources and supplies the prelude and link object. The frontend requires the selected prelude when launched by the driver. The compiler still implements reserved operations and validates their use. Build outputs carry a `.target.json` receipt. The clock canaries are test providers. Native-object replacement can reuse compiled modules with the same compatibility key. Prelude changes require recompilation because imported generic and inline code can depend on those bytes. Add `--self-host` to the architecture build to compare successive frontend binaries and LLVM output.

The build also tests an ordinary bounded byte-reader struct and compares the existing and v1.1.0 compiler's emitted LLVM IR and optimized assembly for a fixed buffer with runtime indexing.

Kite checks each return, infers the borrowed input or owned field and writes the result to the compiled interface. The [returned-view tests](architecture/returned-views.py) cover ambiguity and recompilation. The mapped-file probe uses a sealed Linux memfd, opened read-only through the prototype's native provider. Assigning its owning handle to null releases the mapping. Rejected cases retain their terminal diagnostics under `rejection-*.txt` in the printed build directory.

The packet demo infers a borrow of an owned buffer field from the return expression. The Linux arena fixture binds a v1.1.0 native owner to one lexical scope and checks block reclamation across exit paths. Its uninstrumented code-generation comparison emits `codegen-*.opt.ll` and `codegen-*.s` in the printed build directory.

The terminal ownership join supports a single-armed release immediately before a literal return, where moving the surviving drop to the incoming edge preserves cleanup order. In `share-by-default` mode, a direct local alias of a record such as `HttpRequest` uses the same borrow rules as an explicit `view<T>`. An alias can be initialized from another alias or rebound in the same scope. Records with a header view use the same checks as explicit views of those records. Ending an alias leaves the owner live. Replacement with `new` ends the original owner's lifetime. A checked branch or loop can also replace one whole record owner from a fresh no-argument constructor or factory.

For a fresh-checkout walkthrough, see the [v1.1.0 two-module packet demo](architecture/demo/README.md).

### Project-wide default for module semantics

Run `clythc new PROJECT` with the post-V1.0.0 compiler produced by the architecture build. Then run `clythc build PROJECT -o PROGRAM` with that same compiler. The generator selects `copy-by-default`. The same rule applies if the setting is absent. To test experimental sharing, set `Build.ModuleSemantics` to `"share-by-default"` and expect `CLY3302`. See [the project example](../../README.md#copying-and-borrowing) and the [ownership tests](architecture/SHARING-QUALIFICATION.md).

In the isolated compiler, set `Build.ModuleSemantics` in the project's existing JSON configuration:

```json
{
  "Build": {
    "BuildTool": "Clyth",
    "ModuleSemantics": "share-by-default"
  }
}
```

The compiler reads the nearest `project.json` above the input file or source directory. Use `copy-by-default` for independent copies, which is also the default without a setting. A module can override the project with a first-line `module-semantics: copy-by-default` or `module-semantics: share-by-default` declaration. A directory compilation has one effective mode and rejects conflicting overrides. These settings use the existing JSON format. Source order still comes from `sources.txt`.

The short initializer `Obj a = view b;` borrows a direct local binding with the same checks as `view<Obj> a = b;`. A second borrow `Obj c = view a;` tracks the original owner `b`. Ending `a` leaves `c` usable. In copy mode, clearing the owner `b` then ends the borrow. In share mode, Kite can keep the whole object alive through `c` even after `b = null;`. See the [counted example](SHARING_LIMITS.md#clear-a-name-while-another-name-survives). In copy-by-default mode, `Obj a = b;` still makes an independent copy when the type implements `Copyable`.

A local can start borrowing after its declaration. In a sharing module, `Box b; b = a;` has the same effect as `Box b = a;`. In a copying module use `Box b; b = view a;` to request that borrow. If `b` already owns a different object, Kite must account for that object before changing the role of `b`. Views of discarded storage expire. A whole-object alias proven to survive in share mode keeps its original identity. This change of role must be local to the current scope. To select an object conditionally, start with a borrow and rebind it on the desired branch.

Compiled v1.1.0 modules carry the mode selected at build time. The importing project's mode applies to its own sources. A rebuilt module with a changed mode invalidates dependent compiled modules that still reference its previous digest. Build receipts record the effective mode and semantic input digest. The v1.1.0 module archive header has changed, so rebuild archives produced by earlier prototypes.

### Nested arena cleanup experiment

The isolated `arenaPath` prototype supports the tested `Path` shape with `points`, `labels`, and an owned `PathChild` containing `Vector<Position>`. A main source file can inherit sharing from `project.json`. Both aliases observe mutations to the child vector. Replacing `labels` preserves a view into the child vector, while replacing `child` invalidates that view. The compiler requires the arena to outlive its lexical paths. Cleanup still runs each child's normal drop before releasing the arena blocks.

After building and passing the architecture suite, run the focused comparison using the work directory it printed:

```sh
python3 -B compiler/development/architecture/path-benchmark.py "$BUILD"
```

The script uses the v1.1.0 SDK's musl toolchain at `-O2` with LTO off and pins trials to one CPU using Linux `taskset`. Both variants do the same construction, append, read, checksum, and cleanup. Total timing uses binaries without per-phase timestamps. Separate runs timestamp construction, use, and cleanup or count allocations. The script saves the generated source, LLVM IR, selected assembly, allocation counts, raw observations, and summaries under `nested-path-benchmark/` in the work directory. On x86-64, the 128-byte block payload holds up to five of the tested 24-byte `Path` descriptors. Child objects and collection backing storage use their existing allocations.

### Runtime-sized Position batches

The focused Position comparison keeps every object in a vector until a second read pass, then releases the batch. Run it against the passing architecture build:

```sh
python3 -B compiler/development/architecture/position-benchmark.py "$BUILD"
```

Pass `--cpu CPU` to select the caller core and `--peer CPU` on a different physical core to include one-arena lookahead. The ordinary variant uses the compiler's emitted ownership and allocation code. For the arena variant, the benchmark driver retargets only the scalar object's generated allocation and matched frees in LLVM IR. The harness owns the arena and releases or resets it after the generated function destroys the pointer directory. This is a focused allocation comparison and adds no language rule for storing arena views in an outer vector.

Each lane uses the same dynamically sized pointer directory, object stores, bounds behavior, and checksum. The script times separate binaries with allocation auditing disabled, and independently verifies that the ordinary path still calls `malloc` for every object. The audit reports block allocations, peak unused payload immediately after block acquisition, unused payload after filling the batch, and peak requested bytes. Requested bytes include the live directory buffer but exclude allocator metadata, transient realloc overlap and instrumentation. Separate latency runs report p50 and p95; portable release and full benchmark infrastructure remain separate.

### Bulk Position slices

The approved v1.1.0 target adds `PositionSlice`, a bounded slice for the two-`int32`, destructor-free Position layout. Create it with a borrowed `MemoryArena` and a runtime capacity, append both fields together, and read initialized positions with `xAt` and `yAt`. It uses the existing backing-capture rules for calls and returns. A lexical `arenaReset(arena);` releases the blocks and invalidates previously captured views before the owner can be reused. The reset operation requires a local owner in the current scope. The prototype exposes neither raw addresses nor general typed arena placement.

After the architecture suite prints its passing work directory, run the source-built controls:

```sh
python3 -B compiler/development/architecture/bulk-position-benchmark.py .build/architecture/WORK_DIRECTORY --cpu 0
```

The owned control allocates each Position and holds its address in a vector until the read pass. Both arena controls use contiguous storage. The fitted per-object control claims each cell with a checked cursor, while bulk reserves the entire range once and initializes each cell by direct stores. All three use the same inputs and checksum. The runner archives optimized LLVM, assembly, separate reservation-count audits, raw trials, and summaries. The nested Path benchmark remains a separate managed-object comparison.

The comparison also includes an exclusively owned contiguous Position array backed by one ordinary heap allocation. Its private span uses the same layout and checks as the bulk arena slice. Both bulk controls can rewind their initialized prefix and reuse the existing allocation. The reuse trials time steady-state batches after that allocation, and a separate audit checks allocations and releases across the whole run.

An approved v1.1.0 target enables local batch grouping for an ordinary pointer directory with a proved construction loop and no independently escaping member. It keeps the directory and its access checks. A bounded reservation can supply the scalar records, and its failure falls back to ordinary per-record allocation. Directory cleanup frees the reservation once or drops the independent records when the fallback was used. The benchmark compiles byte-identical source with grouping enabled and disabled. Stack placement and independently transferable elements retain their existing lowering.

The direct-grouping target additionally omits the private pointer table on the slab path. The proof fixes publication order to the construction index and admits only local scalar observations of members or the directory size. The scalar read-loop lowering selects slab indexing or the ordinary pointer-table loop before the loop starts. Other checked reads still select the backing after their bounds check. The ordinary representation remains available when the proof fails or the slab reservation cannot be used.

The deferred-fill target additionally separates the slab construction loop when Kite can prove a trivial record, scalar arithmetic without calls, one construction per unit-stride index, and no exit or observation of the initialized prefix inside the loop. That path initializes storage first and publishes the length once after the loop. Failed slab reservation and unproved initialization keep the previous allocation and cleanup behavior. The source-built comparison includes both direct indexing with per-item publication and direct indexing with deferred publication.

### Mixed-mode HTTP correctness

The historical comparison fixture builds the locally pinned `web@0.1.1` sources in both semantic modes and holds `h2wire@0.1.0` fixed in copy mode. Use the archive directory prepared by the official-source workflow or supply another directory with the same pinned ZIPs.

```sh
python3 -B compiler/development/architecture/http-semantics.py \
    "$BUILD/selfhost-generation-3" \
    --archives .build/official-sources --work .build/architecture/http-semantics
```

The fixture preserves the server package API and uses a bounded test sender on `TcpSocket`. The recording server binds only to a system-assigned IPv4 loopback port. The four caller/library combinations exchange the same three requests, and the separate native audit counts the real socket acquisitions and closes. The script supports `--prepare-only` and `--run-only` for environments that grant loopback access separately. It saves the requests, negative diagnostics, source, and audit binaries in the work directory.

Add `--headers-only` to exercise `HttpRequest` in all four caller/library combinations without opening sockets. An explicit request view, a `view` initializer in copy mode, and a plain share-mode binding all observe shared header edits. A request built by `deriveRequest` has independent headers. Replacing the header values through the owner expires the old values view, leaves the names view live, and lets both names read the new values. In copy mode, clearing the owner expires the direct and chained request views. In share mode, a live whole-request alias can keep the request alive after that name is cleared. Neither mode keeps an element alive after removal. Invalid reads report CLY2101. Replacing the owned header vector through any borrowed spelling is rejected at the assignment. Plain assignment in copy mode still requires a copy implementation.

The same command also tests rebinding, separately compiled helpers, and a local wrapper that contains a header view. At function-body scope, two straight-line arms can each replace the same owned dense vector field once. The replacement may copy a local value or call a no-argument owning factory. The arms can also write scalar fields or dense elements using simple values, or return early. A fresh view reads the selected field after the join. Earlier borrows remain live when every continuing path preserves their backing.

The loop probe covers a top-level `while` with simple conditions, nested straight-line field joins, `continue`, and `break`. A fresh view loads the current vector after either kind of edge. Earlier views expire when a replacement can reach their read. One carried borrow can be assigned from a provably stable sibling field and read on the next iteration. Kite checks all possible origins statically and the application stores only the borrowed address. For local record borrows, the v1.1.0 compiler can also follow multiple names independently through nested `while` loops. Each name keeps the object selected on its path, including across `continue`. Replacing that object expires a later read through the name. Rebinding a different name leaves the first one alone. The frame-reader regression suite compares implicit sharing, short `view`, and full `view<T>` declarations against expected values and stale-read diagnostics. Instrumented tests check actual request and vector cleanup after normal return, early return, break, and a factory exception after previous iterations committed replacements.

The whole-owner cases use the same branch and loop join. Kite merges static origins for each owner changed by a conditional. An address slot holds the record each binding currently owns. Construction must succeed before the slot changes. Normal and exceptional cleanup read that slot. A sharing project can retain the original request through a whole-object alias on the simple factory branch. A projected view and an explicit copy-mode borrow still depend on their original backing. The suite also checks a [remaining field replacement restriction](SHARING_LIMITS.md#replacing-a-field-while-an-earlier-object-is-still-needed).

A branch may replace a scalar record through a verified factory and then rebind one or more existing aliases. The compiler merges each continuing alias independently, and keeps any still-owed cleanup with the owner. A second alias follows the previous object. It remains usable only if Kite can keep that object alive on every path reaching the read. A failed second replacement unwinds the first committed result once.

After a whole-owner join, a direct write to an owned dense field updates the field origin for every possible current record. A fresh projection reads the new field, and older projections of unrelated fields stay valid. The composed request and buffer test returns projections from separately compiled helpers, stores them in wrappers, and reuses the request and buffer in a loop. Joins with arbitrary statements inside a replacing arm and joins inside an active exception handler still require a wider proof.

A direct helper call can now occur between two owner replacements in a top-level conditional. Kite checks the helper body from the source unit or its compiler-bound module interface. The proof covers a single borrowed record argument, direct reads and returns, literal writes to scalar fields or dense elements, a literal typed raise, and calls to other helpers with the same proof. Kite infers the origin of each returned view. The separate body check establishes which storage stays live during the call. Unknown, recursive, or indirect effects do not receive a preservation certificate.

An implicit record alias can also be initialized from a borrowed function parameter. The caller still determines its backing lifetime. An ordinarily owned `Path` and an arena-backed `Path` can both be borrowed this way. In the v1.1.0 compiler, assignment from a local name or one of its directly named record fields to an ordinary record, growable Vector, Map or Set shares the object in share mode. For example, after `Vector<int32> b=a; b[0]=9;`, both names read 9 at index zero. Use `a.deepCopy()` for an independent vector. In copy mode, plain assignment still copies a copyable value and `Vector<int32> b=view a;` shares it. Fixed arrays retain their existing rules. A view of a managed vector element refers to the element object. A direct alias can append through the same local owner. Growth moves the pointer directory and preserves the element object. Clearing the owner or its direct alias destroys the elements. Transferring an individual managed element still requires the owner.

The compiler checks a direct helper between worker launch and join by following its verified call graph and checking each scalar or independent local argument. It rejects access to a busy owner through another name. Between complementary tests, a helper used to compute a scalar must also leave the controlling decision unchanged.

Kite compares stable Boolean conditions with a reduced decision graph. Up to four separate decisions can refine an ownership path. A six-input expression is one decision. Infeasible combinations of overlapping decisions drop out of the join. A changed input, an unknown call effect or a proof budget exhausted during analysis cannot justify dropping a path. The compiler retains the normal conservative check in those cases. These facts never become runtime state.

A local record with a single view field can now store a different owner on each loop iteration. For example, `t.item = b` changes which object a later `t.item` reads. If the loop runs zero times, the constructor's choice still counts. If two records start with the same view, updating one leaves the other unchanged. Kite follows these assignments at compile time. Its diagnostic points to the binding, the operation that ended its lifetime and the later read. The direct owner must be a live enclosing record with scalar fields and no destructor.

Run `python3 -B compiler/development/architecture/workloads/sharing-limits.py "$(command -v clythc)" .build/stored-inputs --stored-inputs` to check these cases.

Run `python3 -B compiler/development/architecture/workloads/sharing-limits.py "$(command -v clythc)" .build/four-inputs --four-inputs`. Repeat with fresh output directories and `--wide-inputs` and `--combined-inputs` for the six-input and overlapping predicate cases.

Kite can use complementary tests of the same unchanged local Boolean to distinguish a replacement path from a read of an older alias. It checks the origins again at loop entry. Direct synchronous helpers may branch on simple scalar fields, edit unrelated contents, call other verified helpers or raise a typed exception. Each arm must satisfy the storage-preservation check. A callback with no checked contract cannot establish preservation. For an exact local directory of plain scalar records, a verified helper that conditionally clears its elements expires existing element views at the call. The descriptor and unrelated owners remain usable. A separately compiled synchronous helper can forward the same borrowed vector to another verified helper. Kite checks the entire chain, including literal boolean arguments and conditional clears. A known preserving call leaves an element view usable. A possible clear expires it, including when a clear can reach a handler through a forwarding call. Complementary tests of an unchanged local boolean can now enclose intervening scalar declarations, simple arithmetic and verified preserving calls. Code between the tests must be safe on both paths. An assignment to the flag or an unverified call ends the refinement. The v1.1.0 callback type `void(view<Vector<Sample>>)` is a synchronous, read-only observer. Kite checks the target and each forwarder. Both normal return and an exception end the call without retaining an argument.

A worker borrowing a vector holds exclusive access until its join. Kite tracks each handle and the actual storage it borrows. A second worker can borrow a separate local owner. Joining one handle releases only its own borrow. A helper can pass an incoming view to a worker and wait for it before returning. The launch can precede a `try` whose first operation is that worker’s join. Calls with unknown effects, overlap through another name and returning the lending handle are rejected.

When a branch reselects an alias and replaces an owner, Kite merges the cleanup slots and the selected address separately. An unchanged Boolean value parameter can also be tested through a local `bool same = flag;` snapshot used only in simple conditions. The compiler drops that refinement on reassignment. Run the [three-spelling stress tests](architecture/workloads/sharing-limits.py) and the [mixed-module worker checks](architecture/worker-effects.py) with a fresh output directory for each.

```sh
python3 -B compiler/development/architecture/workloads/sharing-limits.py "$(command -v clythc)" .build/loan-matrix
python3 -B compiler/development/architecture/worker-effects.py "$(command -v clythc)" .build/worker-effects
```

A synchronous visitor can declare which arguments it may clear and which exception leaves their backing intact. For example, `void(may_clear view<Vector<Sample>>) preserves_on(Stopped) visit` permits clearing on normal return. On a `Stopped` exit the caller can still read its pre-call element view. Scalar edits made before the throw remain visible. Kite checks the target and every forwarder, accounts for repeated arguments, and follows the exception that actually leaves a handler. Changing the effect or the bound implementation invalidates stale dependent modules.

The body verifier supports one or two borrowed arguments, including different types. Checked operations include in-place scalar edits, length reads, selected accessor calls and clearing a marked vector whose element cleanup is understood. Unknown native effects, arbitrary destruction, retention and unchecked reentry cannot establish preservation. A compiled module carries the verified interface. The proof introduces no runtime borrow counter. See the [v1.1.0 contract and coverage matrix](architecture/SHARING-QUALIFICATION.md) for examples, limits and reproduction commands.

The HTTP probe compares native `.text` for implicit record sharing and explicit borrowing and records the LLVM call inventory for the same function without aliases in `join-codegen.json`. The code comparison requires GNU `objcopy`.

The [binary frame reader](architecture/frame-reader/app/main.clyth) reads two little-endian samples from a file. Its project enables sharing. Its dispatcher and sample-storage helpers are compiled as separate copy-mode modules. The probe builds the same decoder with explicit views, checks both outputs, and counts actual releases on normal and throwing paths. It also compares native instructions with a decoder that reads its calibration owner directly. To run it against a v1.1.0 SDK:

```sh
python3 -B compiler/development/architecture/frame-reader/verify.py \
  "$BUILD/selfhost-generation-3" "$BUILD/frame-reader-recheck"
```


Kite records the backing of each live element view at a possible throw. Nested try blocks have separate incoming edges. An unmatched throw reaches the enclosing handler with its original type. The analysis also follows a handler that raises a different type. A scalar read in a handler is permitted if the backing survives every path to that read, including loop back-edges. A branch that clears the vector and returns cannot reach a later read. An unchanged boolean value parameter can distinguish two complementary guards. The compiler checks those facts on its control-flow graph, before producing an executable.

For an indexed record or a helper returning a view, these declarations borrow the same object:

| Module setting | Declaration |
|---|---|
| Either | `view<Sample> row = rows[0];` |
| Copy by default | `Sample row = view rows[0];` |
| Share by default | `Sample row = rows[0];` |

The frame-reader tests also use a separately compiled forwarder in place of `rows[0]`. Clearing the vector or destroying its owner ends the borrow. The v1.1.0 indexed replacement accepts a known occupied literal slot on a local owner and a fresh plain record with no custom constructor. A borrow of a different known slot remains valid. Copy-mode assignment still uses the type’s ordinary copying rules.

A lexical declaration such as `Point p = view new Point();` can supply the unnamed object with a local owner. This experiment covers records containing integer or boolean fields and no custom destructor. Constructor failure follows the ordinary owner's cleanup path. Returning the view from the function fails the escape check. The placement test compares the compiled function with one written using a named owner and inspects the object code in the compiled module.

The restored-handler proof currently covers scalar field reads and verified scalar readers. Publishing a recovered reference through an unverified interface needs an additional escape contract. A callback that takes the borrowed vector must have a checked synchronous body. Unknown native code cannot supply that proof.

### Check allocations at program exit

In the staged Linux v1.1.0 SDK, run `clyth-memcheck main.clyth` or `clyth-memcheck ./project -- input.txt`. The command builds and runs the program with an extra diagnostic object. Normal builds omit it. Test each important exit path and join worker threads before shutdown. A zero status means the program succeeded and the main mimalloc heap had no new blocks at the final scan. Status 1 indicates a failed program, 2 an incomplete check or build error, and 3 outstanding allocations, including reachable ones.

The scan needs Python 3 and a readable `/proc/self/task`. It excludes startup allocations by address and size, so reuse of a startup address can obscure a new block. It cannot check other heaps, direct mappings, descriptors or every invalid access. See [the regression checks](architecture/memcheck/check.py) and [allocation history tests](architecture/performance-v110/README.md).

## Borrow annotations in v1.1.0

In share mode, an ordinary helper can take a vector, edit it and return it without writing `view`. You can still write `view` to make the borrow obvious. It allows the same edits. In copy mode, use `view<T>` for borrowed parameters and results. A separate module keeps its own rules.

[The three return choices](architecture/examples/returned-views/) show the difference between returning an input, a snapshot and a new object. [The signature checks](architecture/share-signatures.py) cover module forwarding, field and element origins, stale results, rebuilding a changed contract and the generated code. The inferred contract applies to ordinary synchronous functions. Callback effects, concurrent loans, stored fields and native ABIs have separate rules.

[Follow a source statement through the frontend and Kite](FRONTEND.md).
