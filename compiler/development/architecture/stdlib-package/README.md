# Clyth standard library

The `clyth-stdlib` package uses 21 core source files for the v1.1.0 compiler. Its source stays available to Kite for generic specialization and inlining. The compiler can select an approved library once for an application and its imported packages. The compiler executable and its own host library keep their identities across application target selections.

The public interfaces include vectors, arrays, maps, sets, linked lists, sorting, strings, hashing, JSON, file streams, TCP sockets, polling, threads, exceptions, native child process supervision, and fixed-size secret storage. The compiler still defines the representation and primitive operations of vectors, arrays and strings. Library functions assemble those operations into the public APIs. Map, Set and List implement their storage algorithms in this package.

## Integer insertion

For integer keys and plain values, Map and Set can claim an empty lane in the first group directly. The full-group path still records overflow and follows the same probe order. The Boost-derived group layout, hash selection and ownership rules are unchanged. See [implementation provenance](UPSTREAM_PROVENANCE.md).

For owned keys with plain values, lookups can use the matched row directly. Erasure still uses the slot index. The implementation shares the probe and equality logic between the two paths. Keys with identical hashes still need equality checks.

## Build and install

Use a Linux v1.1.0 SDK with the approved-library record capability and the recorded runtime interfaces for TCP, IPv4 name resolution, UTC, secret-file reads, Linux pidfd-based child supervision, and the POSIX terminal lease used by the serial package. The frozen V1.0.0 compiler predates target selection. Python 3 builds the target artifact by combining the listed Clyth sources and copying the verified target runtime object from the SDK. The object provides the platform ABI for the selected architecture. Each platform needs its own target artifact.

From this repository, with `SDK` set to the absolute SDK directory containing `target-library.json`, run:

```bash
python3 -B scripts/render-licenses.py --check
python3 -B build-target.py --sdk "$SDK" --out build/target
sha256sum build/target/manifest.json
```

Before trusting a prebuilt target, compare its manifest SHA-256 with the independently obtained release checksum. A trusted prelude can use compiler-reserved storage operations. For a target you have just built from reviewed source, install that digest for the current user:

```bash
pin=$(sha256sum build/target/manifest.json | cut -d' ' -f1)
"$SDK/bin/clythc" install-stdlib build/target/manifest.json "$pin"
"$SDK/bin/clythc" new build/hello
python3 - build/hello/project.json "$pin" <<'PY'
import json, sys
from pathlib import Path
p = Path(sys.argv[1])
cfg = json.loads(p.read_bytes())
cfg["Build"]["StandardLibrary"] = sys.argv[2]
p.write_text(json.dumps(cfg, indent=2) + "\n")
PY
cp examples/collections.clyth build/hello/main.clyth
"$SDK/bin/clythc" build build/hello -o build/hello-program
./build/hello-program
```

Expected output:

```text
sum = 55
```

`Build.StandardLibrary` pins the complete target manifest by SHA-256. Omit it to select the SDK default. `--target-library PATH` explicitly selects an approved manifest for one command. `clythc install-stdlib` verifies and installs manifests under `$XDG_DATA_HOME/clyth/targets`, or `~/.local/share/clyth/targets` by default. The user owns this directory. For manual/offline use, copy the repository or extract the release source archive and follow the same steps. The release includes source and a separate platform target archive. The app's `.target.json` file records its selected manifest, implementation, compiler and module compatibility hashes.

The package source can also be installed into an independent directory using the native package manager once this version is published. Use a separate lock for this build input:

```bash
mkdir stdlib-source && cd stdlib-source
clythp lock clyth-stdlib
clythp sync clyth.lock --dest installed
```

Build the target from the installed package's `build-target.py`. Compiler input uses the target selection above. The optional `import clyth-stdlib` names the selected prelude and introduces no second copy.

## Runtime and compiler responsibilities

All package type declarations use `struct`. The v1.1.0 frontend diagnoses the retired `intrinsic_struct` spelling in application source and in approved target preludes. The published V1 compiler continues to accept its original prelude. Ordinary structs supply methods, generic specialization and ownership cleanup for method-bearing records. An approved adapter can declare `CPointer<int32>` fields and pair each acquisition with the matching provider call in `void on_free()`. Release owned fields in reverse acquisition order. A `view<CPointer<int32>>` field can borrow an initialized sibling owner and has no release call. On failure Kite emits cleanup for just the initialized prefix. Older adapters using `int32*` with `intrinsic_OnFree` still work. Application and ordinary package code cannot grant themselves this privilege. This narrower boundary currently covers `NativeCell`, `NativeCellPair` and `DMABuffer`. The DMA API needs a platform-provided acquisition/release pair when used.

The package ships Clyth implementations and verification/build scripts. The platform target additionally carries the SDK's native ABI object for storage, clocks, sockets, files and threads. The SDK supplies the musl-based toolchain, mimalloc and compiler runtime. No foreign library source is compiled by the package build. StringZilla-derived memory lowering and STC-influenced compiler string representation belong to the compiler; application notices also cover those SDK components. The JSON implementation and sorting code are original Clyth.

Source modules built for one target can use a compatible native implementation with an unchanged frontend, prelude, ABI and language semantics. A changed prelude invalidates cached modules, including changes to inlineable function bodies. A new target cannot silently substitute a different implementation for an installed pin.

## Testing and reproduction

Run the focused checks using `python3 -B tests/check.py --sdk "$SDK" --work build/qualification`. They use GNU binutils to link a test-only native clock implementation. Use `python3 -B tests/registry-check.py --sdk "$SDK" --cli /path/to/clythp --work build/registry-check` for offline installation, automatic package linking and compatibility rejection. The collections sample above exercises the installed target. Build the same selection in two new output directories and compare `prelude`, `native`, `notices`, and `manifest.json` for byte identity. The package source archive and platform assets are reproducible with `python3 -B build-release.py --cli /path/to/clythp --sdk "$SDK" --out artifacts/v1.1.0`. The archive contains the versioned source; every target manifest refers to its own payloads by content digest. Registry registration and publication are manual.

### Upstream Acknowledgment & Maintenance Responsibility

Clyth gratefully acknowledges the original developers, maintainers, and contributors whose open-source implementations have contributed to the development of its compiler, standard library, and package ecosystem.

Where an upstream implementation has been ported, translated, or adapted into Clyth, the resulting implementation is independently developed and maintained by the Clyth project. These adaptations are not official upstream releases and do not imply endorsement, affiliation, or maintenance responsibility on the part of the original developers.

Bug reports, feature requests, performance concerns, and support requests specific to Clyth implementations should be directed to the respective Clyth repository rather than to the original upstream maintainers.

All applicable upstream copyrights, licensing terms, and implementation provenance are preserved and acknowledged.

## Licensing & Implementation Provenance

| File | Description |
|---|---|
| [LICENSE](LICENSE) | MIT license covering original Clyth contributions, adaptations, and modifications. |
| [UPSTREAM_PROVENANCE.md](UPSTREAM_PROVENANCE.md) | Technical provenance, pinned upstream commits, original authors, applicable licenses, adapted components, and Clyth-specific modifications. |
| [ExternalLicenses.json](ExternalLicenses.json) | Canonical machine-readable external licensing records, including applicable license texts and copyright notices. |
| [ExternalLicenses.md](ExternalLicenses.md) | Generated human-readable representation of the external licensing records. |

Applicable upstream terms remain in effect for derived material.
