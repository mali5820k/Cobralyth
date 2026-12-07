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

The repository's [container and string attribution registry](ExternalLicenses.json) records upstream revisions, original notices, and the portions of Clyth derived from each implementation. It also identifies independent compiler work. In particular, the STC string port exposed an incorrect LLVM alias annotation. The correction to Kite's byte-access lowering was independently implemented in Clyth. The STC-derived string representation and the CC-derived vector splice lowering have separate entries. Experimental builds produce a notice bundle alongside each compiled program or module. [Experimental build and evidence](experimental/containers/README.md)

The official V1 payload includes native Clyth JSON, native web protocol handling,
CC-derived collection algorithms, the rapidhash provider, and a private Zig 0.16.0
SDK. It does not ship rapidyaml, llhttp, wslay or yyjson. yyjson is an explicitly
fetched optional comparator package. Its revision and notice are recorded with
benchmark results, not pinned as a core dependency.

SDK provenance includes LLVM/Clang/LLD 21.1.0, zlib 1.3.1 and zstd 1.5.2 from the
checksum-verified official zig-bootstrap-0.16.0 archive. Original SDK libc/header
notices are preserved. See licenses/zig-embedded/sources.json and the staged
licenses/provenance.json for exact notice hashes and distribution roles.

## Support boundary

Questions or bug reports concerning Clyth translations, bindings, package metadata, protocol behavior, or Clyth-specific build integration should be directed to the Clyth project rather than upstream maintainers. This statement does not modify or replace any upstream license text.

## Compiler and collection lineage

| Component | Source and boundary |
|---|---|
| Vector and List | CC supplies contiguous growth/splice and doubly linked algorithms. Clyth owns type specialization, value copying, transfer and cleanup. |
| Map and Set | CC supplies the bucket and metadata algorithms. Clyth supplies owned-row transactions. STC and M*LIB table alternatives remain private experiments. |
| Fixed arrays | Original Clyth shape, lifetime and native lowering. Scalar bulk movement uses LLVM intrinsics. |
| Public counted string | Original Clyth ABI and ownership. The lexical-buffer threshold of 22 bytes follows STC's LP64 cstr representation (Tyge Løvset, MIT). The byte layout, direct slice lowering, exceptional edges and cleanup in Kite are independent implementations. |
| Hashing | The native Clyth RapidHash algorithm and constants derive from pinned RapidHash. Kite's hash selection and specialization are original. |
| Raw span lowering | Original Kite correction for byte-addressed memory with unproven type separation or alignment. STC provided the motivating counterexample. |

The production build packages conservative CC, RapidHash, STC, Zig and musl notices. The production driver attaches those notices beside compiled executables and modules and includes accompanying version-1 notice bundles on explicit module and native object inputs. Authors supplying native objects remain responsible for their own upstream notices.

### Native allocator

Production Linux builds link Microsoft Research's mimalloc v3.7.1 as a static object. The files under `third-party/mimalloc/{include,src}` come directly from the upstream release and retain their copyright headers. Its MIT license is in `third-party/mimalloc/LICENSE` and the compiled application's notice bundle. Clyth supplies the zero-size reallocation ABI adapter in `runtime/allocator.c`. The Go seed, bootstrap Stage 1 and historical releases retain their original allocators. Experimental jemalloc relinks used its own BSD license and are excluded from distributions.
