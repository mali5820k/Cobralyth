# Third-Party Translation and Integration Provenance

Clyth preserves upstream license notices and records the exact revisions used as translation or integration foundations. Upstream project names identify provenance only and do not imply endorsement, affiliation, sponsorship, maintenance, or support of Clyth.

## CC (Convenient Containers)

- Upstream project: JacksonAllan/CC
- Revision: `2d62942eb2369b5387e0c4f2aa06f052004d16e0`
- Upstream release represented by that revision: CC v1.4.3
- License: MIT
- Upstream copyright notice: Copyright (c) 2022-2025 Jackson L. Allan
- Preserved license: `third-party-licenses/CC-LICENSE`

Clyth's collection implementation is a translation/adaptation of selected CC algorithms into native Clyth source. It is not an upstream CC distribution and is not maintained, endorsed, sponsored, or supported by Jackson L. Allan or the CC project. Clyth-specific translations, modifications, protocol integration, generic lowering, lifetime behavior, MECC integration, and defects introduced by those changes are the responsibility of the Clyth project. The upstream MIT license and disclaimer remain applicable to the upstream material on which the translation is based.

## Distribution boundary

The repository's [source and distribution attribution registry](ExternalLicenses.json) records upstream revisions, original notices, and the portions of Clyth derived from each implementation. It also identifies independent compiler work. In particular, the STC string port exposed an incorrect LLVM alias annotation. The correction to Kite's byte-access lowering was independently implemented in Clyth. The STC-derived string representation and the CC-derived vector splice lowering have separate entries. Experimental builds produce a notice bundle alongside each compiled program or module. [Experimental build and evidence](experimental/containers/README.md)

The official V1 compiler embeds independent native Clyth JSON,
CC-derived collection algorithms, the rapidhash provider, and a private Zig 0.16.0
SDK. It does not ship rapidyaml, llhttp, wslay or yyjson. yyjson is an explicitly
fetched optional comparator package. Its revision and notice are recorded with
benchmark results, not pinned as a core dependency.

SDK provenance includes LLVM/Clang/LLD 21.1.0, zlib 1.3.1 and zstd 1.5.2 from the
checksum-verified official zig-bootstrap-0.16.0 archive. Original SDK libc/header
notices are preserved. See licenses/zig-embedded/sources.json for exact notice hashes. The SDK carries those original texts in licenses/zig-embedded/.

## Support boundary

Questions or bug reports concerning Clyth translations, bindings, package metadata, protocol behavior, or Clyth-specific build integration should be directed to the Clyth project rather than upstream maintainers. This statement does not modify or replace any upstream license text.

## Compiler and collection lineage

| Component | Source and boundary |
|---|---|
| Vector and List | CC supplies contiguous growth/splice and doubly linked algorithms. Clyth owns type specialization, value copying, transfer and cleanup. |
| Map and Set | Boost.Unordered supplies the group15 control and probing algorithms. CC supplies the payload-storage and independent-copy lineage. The private integer mixer adapts unordered_dense with indirect wyhash lineage. Clyth supplies owned-row transactions. STC and M*LIB table alternatives remain private experiments. |
| Array and Vector sorting | Original Clyth signed-integer radix passes, stable indirect comparison merges, and transactional slot reordering. The qualified implementation is independent of the comparative sorting ports. |
| Counted search and dense extents | Original Kite validated-window lowering and descriptor/element access metadata. The optional midpoint filter adapts StringZilla. CC home comparisons apply to the preceding production release. |
| Fixed arrays | Original Clyth shape, lifetime and native lowering. Scalar bulk movement uses LLVM intrinsics. |
| Public counted string | Original Clyth ABI and ownership. The lexical-buffer threshold of 22 bytes follows STC's LP64 cstr representation (Tyge Løvset, MIT). The byte layout, direct slice lowering, exceptional edges and cleanup in Kite are independent implementations. |
| Hashing | The native Clyth RapidHash algorithm and constants derive from pinned RapidHash. Kite's hash selection and specialization are original. |
| Raw span lowering | Original Kite correction for byte-addressed memory with unproven type separation or alignment. STC provided the motivating counterexample. |

Application distributions carry the original Clyth MIT notice plus conservative CC, RapidHash, STC, unordered_dense/wyhash, StringZilla, Zig, musl and mimalloc notices. The production driver attaches those notices beside compiled executables and modules and includes accompanying version-1 notice bundles on explicit module and native object inputs. Authors supplying native objects remain responsible for their own upstream notices.

### Native allocator

Production Linux builds link Microsoft Research's mimalloc v3.7.1 as a static object. The files under `third-party/mimalloc/{include,src}` come directly from the upstream release and retain their copyright headers. Its MIT license is in `third-party/mimalloc/LICENSE` and the compiled application's notice bundle. Clyth supplies the zero-size reallocation ABI adapter in `runtime/allocator.c`. The Go seed, bootstrap Stage 1 and historical releases retain their original allocators. Experimental jemalloc relinks used its own BSD license and are excluded from distributions.

### Sorting and hash-table comparison sources

The experimental Clyth Driftsort and ipnsort derive from Rust Core, including the Glidesort-derived pivot credited by Rust. A separate full-scratch Glidesort adaptation credits Orson Peters. The native test executable also runs unmodified Glidesort and Quadsort and the installed libstdc++ introsort. The Clyth signed radix implementation, binary-carry natural merge, original-index tie-break and ownership publication are independently written. The original licenses, revision links, implementation differences and generated experiment notices are recorded in the [sorting provenance](experimental/sorting/PROVENANCE.md).

The private integer hash in the production table and experimental integer controls use the single-word multiplier and folded product from Martin Leitner-Ankerl's unordered_dense v4.8.1 at `3234af2c03549bc85656bfd3a86993bf1cd8aef1`. Clyth implements it using the existing RapidHash-derived multiplication fold. The original MIT notice accompanies the experiment. [Hash adapter](experimental/table-study/scalar.clyth) · [Original notice](experimental/table-study/ANKERL-LICENSE.txt)

The production grouped table adapts Boost.Unordered's group15 layout, cached power-of-two group shift, replicated fingerprint words, overflow filter, candidate-group prefetch and quadratic group probing under the Boost Software License. Its aligned SIMD compare and native member projection are independent Kite code. Record payloads use separate storage selected at specialization time. In-place erasure keeps the row and control lane together when verified cleanup and equality cannot call arbitrary user hooks. The installed SDK includes the full Boost notice. The comparison includes native hashbrown (SwissTable), CC/Verstable, Boost, emilib2 and unordered_dense; historical STC and M*LIB controls retain their original measurement identities. [Production source](stdlib/collections/buckets.clyth) · [Research port](experimental/table-study/group15.clyth) · [Registry](ExternalLicenses.json)

**Grouped table implementation boundaries.** Both public facades call the same native Clyth table. CC supplies the key/value row layout and the zero-width Set payload. Boost’s `table_arrays` supplies the grouped element/control layout precedent. Its `find` supplies the filter, conditional prefetch, match-lane iteration, equality check and located slot used by lookup and replacement. Vacant-slot probing follows `nosize_unchecked_emplace_at`. Erase follows `erase`, `recover_slot` and the overflow-based load-limit adjustment. Eligible clones preserve slot layout and metadata following Boost’s fast-copy strategy. Clyth implements its own managed storage selection, copying and publication, fallback for user hooks, and rollback of partially initialized rows. The scalar hasher has the separate ancestry recorded above. [Pinned Boost implementation](https://github.com/boostorg/unordered/blob/11e05a3c4c449a46819f0030e7d105fbc154d476/include/boost/unordered/detail/foa/core.hpp) · [Pinned CC implementation](https://github.com/JacksonAllan/CC/blob/2d62942eb2369b5387e0c4f2aa06f052004d16e0/cc.h) · [Complete Boost license](stdlib/collections/licenses/BOOST-LICENSE.txt)

The experimental Kite storage-effect solver, preservation of private input extents, and late resolution of embedded child addresses are original MIT-licensed Clyth compiler work. Boost’s native lookup and erase paths provided the comparison that exposed redundant address loads. The experimental table changes are adaptations of the existing Boost-derived library and retain its notices.

### Counted bytes and floating-point parsing

The StringZilla study uses Ash Vardanian's v5.3.2 CPU kernels at `3cd0f9bcab97912dd36ca4ca4253f1f46b33ef8e`. The compiler emits a long equality operation and aligned dynamic fill adapted from upstream AVX2 algorithms to ordinary LLVM vectors. The explicit byte scan stays in the experimental directory. The generated substring search applies its midpoint filtering technique to repeated endpoints. Upstream source headers are confined to native comparisons. Clyth's receiver lifetime, literal storage facts, and exception handling are independently implemented. [Source and Apache-2.0 notice](experimental/byte-kernels/licenses)

The numeric conversion comparator is Koleman Nix's C port of fast_float, originally by Daniel Lemire, João Paulo Magalhaes and contributors, pinned at `7e85c6d11a0289d5eead7c1404de8203c52f8cf8`. It is a separately compiled counted decimal-to-IEEE comparison. Clyth JSON preserves the source numeric lexeme. [Source, authors and original licenses](third-party/experimental/ffc)


## Licensing and distribution audit

Original Clyth compiler, runtime adapters, library, developer tools and benchmark clients use the root MIT license, copyright Muhammad H. Ali (mali5820k). Each mixed source identifies its borrowed sections. The original Clyth portions use MIT, alongside the terms applying to each adaptation. The root license does not grant rights in upstream work. The source inventory records the license expression and location of the header for each maintained implementation. Content-pinned inputs, source-location fixtures, and formats that reject comments can carry adjacent SPDX headers. [Root license](LICENSE) · [Source inventory](licenses/source-inventory.json)

| Distribution boundary | Implementation and attribution |
|---|---|
| Compiler and runtime | Original Kite, ABI adapters, cleanup, specialization and drivers use MIT. CC supplies the packed-vector splice algorithm. StringZilla supplies the three named byte-kernel techniques. The Zig SDK, static musl and mimalloc retain their own terms. |
| Production standard library | Original signed radix/counting, natural stable merge, JSON and ownership operations. CC collection operations, RapidHash and the table-private unordered_dense mixer retain their recorded lineage. The STC cutoff is design lineage for independently written public string placement. |
| Optional H2O package | Native Clyth ports from the pinned H2O revision, including nghttp2-derived Huffman tables. Its project source notice bundle is propagated to the module and importing applications. The complete notices identify individual holders for different files. |
| Experimental work | The Rust, Glidesort, M*LIB, STC and Boost-derived experimental ports retain their respective notices. Calling a native library for comparison does not relicense the original benchmark client. ffc.h remains an unmodified comparison dependency. |
| Historical and external | Frozen yyjson and raylib ports and their native controls are separately identified. Native C H2O, OpenSSL and zlib benchmark archives retain embedded license trees. Framework clients use the versions in benchmark manifests and language dependency locks. |

Compilation attaches a conservative SDK notice bundle to each ordinary executable and Clyth module. Include the generated companion when redistributing that artifact. Library authors can supply a version-1 notice bundle adjacent to a source file or to a project’s sources.txt using the suffix .licenses.json. The driver merges those notices with module and object companions. Licenses apply to the incorporated components; they do not determine the license of application-authored code. Source revisions, per-component terms, source URLs and scoped derivation records are available in [ExternalLicenses.json](ExternalLicenses.json).

The lookup-reuse experiments retain Boost.Unordered FOA's group matching, reduced hash, overflow byte, and anti-drift correction in the table implementation. The arithmetic erase candidate adapts `table_core::recover_slot` at the pinned Boost revision above. CC supplies the inherited key/value row layout. The packed row directory, insertion journal, rollback cursor, allocation-page grouping and typed Kite call-preservation proofs are independent MIT-licensed Clyth work. The experimental source and component boundaries are recorded in `ExternalLicenses.json`.

The order-preserving Map clone uses the existing CC-derived row contract and Boost.Unordered grouped metadata, logical slots and anti-drift erasure. The affine key certificate, logical-to-physical directory, partial-copy ownership marks, and Kite's scoped copy selection were independently implemented in Clyth under MIT. The production compiler also verifies indexed traversal demand. The standard library builds the inverse slot directory for enumerating consumers and commits each independently copied value in physical order. [Native implementation boundaries and upstream records](experimental/ordered-clone/README.md)

### Studio typography

The GUI renderer uses unmodified Inter 4.1 Regular/SemiBold and Liberation Mono 2.1.5 Regular. The individual asset hashes, distribution builds, copyrights and OFL-1.1 notices are recorded in `packages/incubator/gui/fonts/provenance.json` and the `gui-inter-fonts` and `gui-liberation-mono` entries of the external registry. The renderer carries original font files and notices. Its source-highlighting tokenizer, layout helpers, semantic widget protocol, color palettes and geometric controls are original Clyth project work.


### Installed CDB desktop

CDB’s source, ownership inspector, timeline and session controls are native Clyth. Its GUI package supplies shared themes and controls. The presenter uses raylib and raygui with SDL2 and the included Inter and Liberation Mono fonts. Its build input and notice ZIP is installed under `lib/clyth/cdb-desktop/share/notices/`.

The SDK privately redistributes the x86-64 musl loader, SDL2, Mesa softpipe, X11/XCB client libraries, libbsd, libmd, libdrm, zlib and GCC runtime libraries for the presenter. The Mesa build uses Xlib and software rendering. The [desktop runtime manifest](compiler/distribution/desktop-runtime/inputs.json) identifies the exact upstream releases, downstream recipe revisions, library hashes and source archives. Original license material is installed beside each component, including the GCC Runtime Library Exception. Distribute the [corresponding source supplement](compiler/distribution/desktop-runtime/README.md) with the SDK. Clyth applications retain their existing link configuration, and the graphical presenter never enters their link graph unless explicitly used by an application.

### Native portable graphics package

The independent `raycore` source package adapts raylib 5.5's collision geometry, packed RGBA blending, software raster operations, counted text traversal, default bitmap glyphs and draw layout. It adapts raygui 4.0's button update, list viewport and hit testing, text bounds, and icon prefixes to explicit Clyth state. Its application binaries use native Clyth code. The CDB presenter continues using the qualified musl raylib/raygui integration. Sources, pinned revisions, and full original Zlib notices are recorded in [the package provenance](packages/incubator/raycore/PROVENANCE.md).
