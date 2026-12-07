# Source licensing and packaging audit

Verified on November 28, 2026 for the x86_64 Linux production SDK. The root MIT grant covers original work by Muhammad H. Ali (mali5820k). The external registry records the copyright and terms of each incorporated implementation separately. [Root license](../LICENSE) · [Component registry](../ExternalLicenses.json) · [Implementation lineage](../THIRD_PARTY_PROVENANCE.md)

## Source and distribution

The maintained-source inventory covers 750 compiler, runtime, library, tooling, experiment, benchmark and test files. It records 412 inline SPDX headers and 338 adjacent license files. Adjacent headers preserve exact compiler inputs, source locations, original benchmark bytes and formats without comment syntax. Exact-byte build declarations also have path annotations. Upstream snapshots keep their original notices. [File-level inventory](source-inventory.json) · [Declaration annotations](../REUSE.toml)

The registry records 25 external components and five separately identified build-tool dependencies. It provides revisions, original notices and section-level derivation for mixed sources. The production sorting, string placement and Kite aliasing entries distinguish original Clyth implementations from experimental ports. For example, the scalar table mixer incorporates unordered_dense and RapidHash work. StringZilla attribution covers the adapted byte equality, fill and substring-search techniques emitted by the compiler. [Production and experimental provenance](../THIRD_PARTY_PROVENANCE.md)

Each compiled application and module carries a companion notice bundle. The compiler includes a conservative set of SDK notices, adds supplied notices for imported source packages, precompiled modules and native objects, and deduplicates repeated components. Distributors should ship the companion with the binary. For external native objects, the object supplier provides its notices. A compiled H2O module and its importing application both carried the additional H2O, nghttp2 and other upstream credits. Tests also covered deterministic regeneration and collisions with input paths. [Packaging test](../tests/release/check-application-notices.py) · [Validation evidence](../tests/release/v1-licensing-validation.json.gz)

A clean source-only bootstrap reproduced the sealed package. Stage 2 and Stage 3 produced identical LLVM and executables. The frontend and the platform, standard-library and allocator objects match the preceding performance-qualified release. Representative native collection and H2O executable bytes also match. The native-link trace contains the generated program and the SDK's platform, standard and allocator objects. RapidHash has a native ABI adapter. CC, STC and M*LIB container libraries do not appear on the link line. Historical performance measurements retain their original release identities. [Source-only receipt](../tests/release/v1-licensing-source-only.json) · [Production qualification](../tests/release/v1-licensing.json)

## Checkout modification times

Earlier consolidation recorded seven corrected paths. This audit found another 58 loose files at Unix time zero. They comprised 39 ecosystem inputs, five Core module files, ten license records and four vendored CC/RapidHash source or notice files. The repair preserved access time and verified SHA-256 before and after changing each file's modification time. The new time records checkout maintenance. The original edit dates are unknown. [Prior repair, all 58 corrections and final inventory](../tests/release/v1-timestamps.json)

The final scan checked regular files, directories and symbolic links independently. It found zero erroneous active timestamps, including on public release selectors. The following counts are loose snapshot files retained with their original metadata.

| Preserved location | Epoch mtimes | Reason for preservation |
|---|---:|---|
| Sealed SDK releases | 374 | Distributed artifact and recovery integrity |
| Historical campaign records | 170 | Original recovery evidence |
| Frozen module translation references | 133 | Original migration inputs |
| Pinned upstream checkouts | 12 | Original external snapshots |

For these 689 files the audit establishes why the dates are retained. It does not establish why every original author or packager chose the epoch. Inside reproducible archives the evidence is explicit. The pinned Zig SDK has 20,832 members with zero mtimes. The verified Clyth module uses zero for each of its three archive members. The bootstrap sets `SOURCE_DATE_EPOCH=0`. These values make package bytes reproducible and are separate from checkout timestamps. Generated work areas, private tooling metadata and the separately maintained documentation website were outside the checkout scan. [Pinned SDK repack](../compiler-support/zig/PROVENANCE.md) · [Bootstrap environment](../compiler/build/chain.py)

## Reproduce the checks

From the project root, run:

```sh
python3 -B scripts/audit-licenses.py
python3 -B scripts/audit-timestamps.py
python3 -B scripts/verify-release.py --development
./build_bootstrapped_binary.sh --verify-source-only
```

The timestamp command is read-only and exits unsuccessfully on an active epoch timestamp. It prints every preserved epoch path and its classification. The license command verifies the checked-in inventory and pinned notices. The comprehensive benchmark campaign was outside the scope of this audit.
