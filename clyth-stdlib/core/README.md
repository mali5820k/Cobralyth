# Clyth standard library

The `clyth-stdlib` package uses 21 core Clyth source files and bundles 17 importable modules for the v1.1.0 compiler. Its source stays available to Kite for generic specialization and inlining. The compiler can select an approved library once for an application and its imported packages. The compiler executable and its own host library keep their identities across application target selections.

The public interfaces include vectors, arrays, maps, sets, linked lists, sorting, strings, hashing, JSON, file streams, TCP sockets, polling, threads, exceptions, native child process supervision, and fixed-size secret storage. The compiler still defines the representation and primitive operations of vectors, arrays and strings. Library functions assemble those operations into the public APIs. Map, Set and List implement their storage algorithms in this package.

## Use the installed SDK

The Linux SDK ships `clyth`, `clythc` and `clythp` together. Use `clyth new report`, enter the new directory and run `clyth build` to create `./app`. Use `clyth check` for diagnostics. Both direct executables remain available.

The seventeen bundled modules are ready to import. For example, `import clyth-http` also links the c-openssl transport. Import c-openssl directly to use its API. Import clyth-tls for the separate native implementation or c-crypto for Mbed TLS and Monocypher. The compiler reads these modules from the SDK without contacting a registry, creating a package cache or writing a project lock. Use `clyth install NAME` for external dependencies. For a shared project, use `clyth lock NAME` and `clyth sync clyth.lock`. Commit `clyth.lock` with the project.

Save this example as `main.clyth` in the project. The parser reads the name from TOML and the output stream prints it.

```clyth
import clyth-parsers
import clyth-logging

int32 main() {
    TomlDocument app = new TomlDocument("name = 'Orbit'");
    stdout.println(app.value("name"));
    return 0;
}
```

```sh
clyth build
./app
```

Expected output is `Orbit`. The SDK includes the matching platform target and the compiled modules listed in [modules.json](modules.json). That file records the inputs for SDK maintainers. Applications need no setup command.

## Reproduce the source release

From the [repository root](../RELEASING.md), run `python3 -B tools/release.py --sdk "$SDK" --out artifacts/v1.1.0` with the complete SDK prefix in `SDK`. The release bundles the core and all modules in one source archive. Compiler distributions provide the platform-specific target and tools.

The compiler can use a different approved platform target as described below. Its runtime and interface must remain compatible with the installed modules.

## Working with text

Use stdout.println("Hello, world!") with clyth-logging for the terminal. Use `writeTextFile(path, text)` to create or replace a file, and `readTextFile(path)` for its entire contents. For a stream, the same file can stay open across writes.

```clyth
int32 main() {
    FileStream log = new FileStream("tasks.txt", "wb");
    log.writeText("Task 1 ");
    log.writeLine("complete");
    log.close();
    emitText(readTextFile("tasks.txt"));
    return 0;
}
```

The program prints `Task 1 complete` and a newline. Use `"ab"` to append or `"rb"` to read. `input.readText(4096)` reads up to 4,096 bytes. A positive limit is required. An empty result marks end of input. Strings preserve embedded zero bytes. A read can split a UTF-8 character. Use the existing byte-vector methods when you need reusable storage. Text operations allocate intermediate buffers. Explicit close reports buffered errors. Scope cleanup closes an open stream on return or unwind.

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

The standalone source archive is also available for people who maintain their own target builds. Selecting a target does not replace the SDK module catalog.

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
