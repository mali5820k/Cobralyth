<div align="center">
  <img src="assets/branding/kite-mascot.png" width="310" alt="Kite, the Clyth mascot, wearing blue boxing gloves">
  <br>
  <img src="assets/branding/clyth-wordmark.png" width="580" alt="C L Y T H — Clear Logic Yields Tremendous Horsepower. Created by Muhammad H. Ali.">
  <hr>
  <p><em>Write with intention,</em></p>
  <br>
  <p><em>Kite pays attention,</em></p>
  <br>
  <p><em>to provide the best performance retention.</em></p>
  <p>A native systems programming language.</p>
  <p>
    <a href="https://mali5820k.github.io/clyth-docs/">Documentation &amp; specification</a> ·
    <a href="https://github.com/mali5820k/Cobralyth/releases">Downloads</a> ·
    <a href="https://github.com/mali5820k/clythp-public-registry">Package registry</a> ·
    <a href="#performance">Benchmarks</a>
  </p>
</div>

# Clyth V1.0.0

Clyth is a statically typed, ahead-of-time compiled systems programming language with familiar C-like syntax, compiler-directed ownership, deterministic cleanup, and native code generation through LLVM.

I started working on Clyth nearly five years ago with the idea that a compiler could take on more of the responsibility involved in managing memory and optimizing a program, without sacrificing the familiarity of C-like syntax or the performance of native code.

The original V0.5.0 Alpha compiler was written in C++ using LLVM's IR construction libraries. Over time, I moved away from that approach, developed a Go bootstrap compiler, designed my own intermediate representation and optimization architecture before lowering to LLVM IR textually via my own library, and eventually brought Clyth to the point where it could compile itself.

The project began before I had access to AI-assisted development. I later made extensive use of AI throughout implementation, experimentation, review, and qualification. Clyth has gone through several architectural redesigns, some of which took months of work before I ultimately decided to abandon them and pursue a different approach.

Clyth has always been a personal passion project, and V1.0.0 is the culmination of that work.

## Release benchmarks

[![Clyth V1.0.0 benchmark highlights](assets/presentation/release-overview.svg)](https://mali5820k.github.io/clyth-docs/#/docs/benchmarking)

The results shown here come from the benchmark campaign documented in [Performance](#performance).

[Explore the benchmarks](https://mali5820k.github.io/clyth-docs/#/docs/benchmarking) · [Read the release presentation (PDF)](assets/presentation/Clyth-V1.0.0.pdf)

## Getting started

The V1.0.0 SDK targets x86-64 Linux. Download the appropriate RPM, Debian package or relocatable binary archive from [Releases](https://github.com/mali5820k/Cobralyth/releases), along with the checksum manifest. The [installation guide](compiler/distribution/INSTALL.md) gives exact installation, upgrade and removal instructions for the selected release. The SDK includes the compiler, standard library, native toolchain, LSP, clythp and experimental CDB.

### Hello, world!

Save this as `main.clyth` (also available in [examples/hello](examples/hello/main.clyth)):

```clyth
int32 main() {
    FileStream console = new FileStream("/dev/stdout", "wb");
    Vector<uint8> message = string_to_bytes("Hello, world!\n");
    int32 written = console.write(message, 0, message.size());
    console.close();
    if (written != message.size()) { return 1; }
    return 0;
}
```

```sh
clythc build main.clyth -o hello
./hello
```

```text
Hello, world!
```

## Ownership and the compiler

Clyth's approach to managed values is simple: **copy by default, view by opting in, transfer by intent.** The compiler determines storage placement and plans cleanup, rather than asking the developer to manually manage every allocation. There is no tracing garbage collector. Native interoperability still requires respecting the external ABI and its lifetime contracts.

Here is a small example from the [ownership conformance suite](tests/conformance/value-view.clyth):

```clyth
int32 main() {
    vector<int32> original = new vector<int32>();
    original.push(10);
    vector<int32> copy = original;
    copy[0] = 20;
    view<vector<int32>> observed = original;
    vector<int32> moved = original.transfer();
    original = null;
    observed[0] = 42;
    if (moved[0] != 42) { return 1; }
    if (copy[0] != 20) { return 2; }
    return 0;
}
```

The copy is independent, the view refers to the original object, and the transfer changes ownership without requiring another independent copy. The compiler checks the lifetime relationships and emits cleanup for the resulting program.

Kite is the semantic analysis and optimization engine. It operates on Core IR, with LAEC-OG (Lifetime-Aware Entanglement & Cleanup — Ownership Graph) resolving ownership and cleanup before LLVM lowering. The goal is to keep useful semantic information available long enough to remove work that would otherwise survive into native code.

```text
Clyth source
    → Frontend and typed Core IR
    → Kite optimization and ownership preparation
    → LAEC-OG resolution and cleanup verification
    → Ownership-resolved Core IR
    → LLVM IR
    → Native executable (Zig/LLVM, musl, mimalloc)
```

The standard library provides native collections, strings, sorting, hashing, JSON, filesystem operations, basic networking and pthread-backed Clythroutines. The shipped implementation also includes generic specialization, copy elimination, lookup reuse and locality-aware collection construction where the compiler can prove those transformations are appropriate. See the [conformance guide](compiler/CONFORMANCE.md) and [language documentation](https://mali5820k.github.io/clyth-docs/) for the language rules and examples.

### Arrays

Clyth supports fixed-length arrays using either `T[]` or `array<T>`.

```clyth
int32[] scores = [10, 20, 30];
array<int32> copy = scores;

copy[0] = 99;
// scores[0] remains 10.
```

Both declarations represent the same array type and follow the same ownership, copying, and bounds rules. The brackets belong to the type; C-style declarations such as `int32 scores[3]` are not supported. For collections that need to grow or shrink, use `Vector<T>`.

See the [array example](examples/array-types/main.clyth) for more.

## Performance

One of my primary goals with Clyth was to achieve native performance comparable to C and C++, while allowing developers to focus on writing their applications rather than manually optimizing every abstraction.

The benchmarks use Clyth's standard library and default production compiler configuration at the time of measurement. The suite covers eight languages: Clyth, C, C++, Rust, Go, Java, C# and JavaScript, with separate JIT and Native AOT measurements for C#. Matched native comparisons are kept separate from idiomatic library and framework comparisons.

![Warm-kernel performance heatmap](assets/presentation/language-heatmap.svg)

![Complete Vector lifecycle throughput](assets/presentation/vector-lifecycle.svg)

The matched HTTP/2 throughput intervals overlap. The Vector lifecycle chart represents a single four-second observation per implementation, not long-duration stability. Cold runs and unsupported workloads are included in the benchmark explorer.

[<img src="assets/presentation/cover.png" width="340" alt="Clyth V1.0.0 release presentation cover">](assets/presentation/Clyth-V1.0.0.pdf)

[Open the complete release presentation (PDF)](assets/presentation/Clyth-V1.0.0.pdf).

See the [benchmark guide](benchmarks/README.md), [campaign methodology](benchmarks/CAMPAIGNS.md), [published data](benchmarks/results/latest.json) and [CSV summary](benchmarks/results/summary.csv). The figures above come from campaign `suite-20261207T053010576724Z`, measured before the array syntax frontend update. The campaign receipts identify the exact measured compiler; these are not new measurements of the updated build. The [website campaign explorer](https://mali5820k.github.io/clyth-docs/#/docs/benchmarking) provides the matching imported evidence.

<details>
<summary>Benchmark test environment</summary>

| Component | Configuration |
|---|---|
| CPU | Intel Core i5-13600K, 14 cores (6P + 8E), 20 threads |
| CPU settings | Stock clocks, undervolted, 140 W power limit |
| Memory | 64 GB DDR5-6000 (6000 MT/s) |
| Motherboard | MSI MPG Z790I Edge WiFi |
| Graphics | AMD Radeon RX 7900 GRE; Intel UHD Graphics 770 |
| OS | Nobara Linux x86-64 |
| Kernel | 7.3.7-201.nobara.fc44.x86_64 |
| Desktop | KDE Plasma 6.8.3 / Wayland |
| Filesystem | ext4 |
| Measured SDK | V1.0.0 benchmark build; musl / mimalloc; ThinLTO disabled |

These are my system settings; the campaign receipts contain the recorded measurement metadata.

</details>

To run a fresh campaign from a prepared source checkout:

```sh
./benchmark.sh plan
./benchmark.sh run
```

## Developer tools and packages

**CDB (Clyth De-Bugger) — Experimental.** CDB provides a graphical workbench and CLI for inspecting recorded execution, locals, threads and ownership transitions. Semantic recording currently requires explicit instrumentation. A compatible instrumented application can be replayed or rerun with changed inputs. Live native breakpoints and stepping use GDB and host LLVM tools. The desktop requires X11 or XWayland; its private musl graphics stack and fonts ship with the SDK. See the [CDB guide](ecosystem/cdb/README.md).

![CDB graphical workbench inspecting a recorded invoice](assets/presentation/cdb-workbench.png)

*CDB desktop workbench at a recorded borrow event.*

**clythp** resolves dependencies from local or HTTPS registries, locks versions, checks source and license integrity, and installs packages for offline compilation. The compiler automatically discovers the project lockfile and builds its installed dependencies. It also works with manually downloaded source modules without clythp.

The [official registry](https://github.com/mali5820k/clythp-public-registry) keeps independently versioned packages separate from the core SDK. Configure its published index in `~/.clythp.json`:

```json
{
  "schemaVersion": 1,
  "sources": [
    {"index": "https://raw.githubusercontent.com/mali5820k/clythp-public-registry/main/clyth-repo-store.json"}
  ]
}
```

To try the HTTP framework, run the following from a writable project directory:

```sh
clythp lock web@0.1.1
clythp sync clyth.lock
clythp verify clyth.lock
clythc build .clythp/current/web@0.1.1/examples/hello.clyth -o hello-http
./hello-http
```

Keep the lock with your project to reproduce its dependency selection. H2O, HTTP routing, cryptography, TLS, GUI, graphics and serial communication are separately distributed packages. The complete offline ecosystem archive is also available through the release distribution. See the [package manager guide](ecosystem/clythp/README.md) and [ecosystem overview](ecosystem/README.md) for package-specific requirements.

## Building from source

### Preparing optional package sources

The Go-seed compiler bootstrap uses the compiler, runtime and core standard library directly. To build SDK developer tools, run ecosystem tests, package the SDK, or prepare benchmarks from a Git checkout, first run:

```sh
python3 -B scripts/prepare-official-sources.py
```

This restores ignored build inputs from checksum-pinned GitHub package releases. The pinned integration-source archive supplies SDK-specific fixtures, build adapters and notices. Place `clyth-1.0.0-integration-sources.tar.gz` in `artifacts/v1.0.0/` or pass `--sdk-source PATH`. Use `--offline` with the populated cache for repeat builds. Preparation runs outside benchmark timing. Applications installed from the SDK can use clythp directly.

The [release qualification record](tests/release/V1_READINESS.md) identifies the public SDK, its validation and known limitations.

The Go seed builds the first Clyth compiler, which then rebuilds itself. Two successive self-hosted builds must produce byte-identical LLVM IR and executables. The release checks also cover native execution, ownership diagnostics, allocation failures, the native ABI and the relocatable SDK.

~~~sh
./build_bootstrapped_binary.sh
python3 -B scripts/verify-release.py
dist/clythc build tests/conformance/value-view.clyth -o .build/value-view
.build/value-view
~~~

To prove that the bootstrap works in a source-only checkout, run `./build_bootstrapped_binary.sh --verify-source-only`. It constructs a fresh checkout, launches the root build there with the original checkout inaccessible, and compares the resulting release identity. The offline build requires Linux Landlock ABI 3+, Go, Python 3.11+, Bash, binutils, XZ and standard Linux tools. The project carries the pinned musl Zig SDK. [Bootstrap and trust boundaries](compiler/BOOTSTRAP.md) · [Clean production build receipt](tests/release/v1-release-source-only.json)

Run `dist/clythc --metadata` to inspect the compiler identity and frontend SHA-256. The release uses musl and mimalloc 3.7.1. See [development coverage and commands](compiler/development/README.md) for the separately maintained development SDK.

### Install from a source checkout

Build the versioned RPM, Debian package, relocatable binary tarball and source archive with `python3 -B scripts/package-release.py`. All binary formats use the same qualified x86-64 Linux SDK. The [distribution guide](compiler/distribution/INSTALL.md) covers build prerequisites, verification, installation, upgrade and removal. For an installation from the checkout, run `./install.sh` to install the standalone compiler in `~/.local`.
Use `PREFIX=/absolute/path ./install.sh` for a separate installation. Add
the prefix’s `bin` directory to your PATH. Run `./uninstall.sh` with the same
prefix to remove the selected installation.

## Repository map

| Path | Contents |
|---|---|
| `compiler/seed-go/`, `compiler/bootstrap-lib/` | Minimal Go seed and its pinned bootstrap prelude |
| `compiler/selfhost/`, `compiler/cli/`, `compiler/build/` | Qualified Clyth frontend, Kite optimization and lifetime verification, LLVM emission, public driver, build and release gates |
| `compiler/development/` | Separately labeled development launcher and pinned SDK identity |
| `stdlib/`, `runtime/` | Embedded compiler-owned Clyth library and required native ABI implementations |
| `lsp/` | Editor-independent language server and editor configurations |
| `packages/native/` | Optional module build inputs and independently linked examples, restored where needed by the preparation script. |
| `ecosystem/`, `packages/incubator/` | [Optional developer tools and source packages](ecosystem/README.md), with build and qualification instructions; remote package inputs are prepared as needed |
| `tests/` | Native execution, language, ownership, module, failure-injection, benchmark publication and release evidence |
| `benchmarks/` | Benchmark applications, measurement harness and the published performance record |
| `scripts/`, `compiler-support/` | Maintained toolchain wrappers, ABI auditing, release verification and pinned SDK payload |
| `third-party/`, `licenses/` | Vendored sources, dependency checksums and attribution |
| `historical/` | Source-only compiler recovery archives, earlier campaigns and ownership models |
| `dist/`, `.build/` | Compiler releases and local build products |

`compiler/seed`, `compiler/stdlib` and `compiler/conformance` retain their old names as relative links. The root build consumes the canonical paths. `module-src/runtime` preserves frozen translation references used for differential tests. Historical scripts, editor tooling and SDK payloads have separate entrypoints and lifecycles.

## Release boundaries and contributing

The [release evidence](tests/release/README.md) describes the compiler's tested behavior. Native TLS and serial support remain experimental; the qualified OpenSSL providers are retained for production HTTPS and signing. Native TLS still needs broader security qualification and independent review, and physical Raspberry Pi/UART validation remains outstanding. ThinLTO is not enabled in the production pipeline; the [linking guide](compiler/distribution/LINKING.md) explains why. CDB replay is not arbitrary reverse native execution. Editor navigation and semantic error recovery also have documented limits.

If you are interested in contributing, I would love to see what you build with Clyth. A small reproducer, expected behavior and a regression fixture are especially helpful when reporting compiler issues. The [diagnostics guide](compiler/DIAGNOSTICS.md) explains diagnostic codes and optimization remarks; the [conformance guide](compiler/CONFORMANCE.md) describes the supported language behavior.

Useful checks from a built checkout:

```sh
dist/clythc check tests/conformance/value-view.clyth
./scripts/test-lsp.sh
python3 -B scripts/audit-licenses.py
python3 -B tests/benchmarks/test_publication.py
```

## Licensing & Implementation Provenance

| File | Description |
|---|---|
| [LICENSE](LICENSE) | MIT license covering original Clyth contributions, adaptations, and modifications. |
| [UPSTREAM_PROVENANCE.md](UPSTREAM_PROVENANCE.md) | Technical provenance, pinned upstream commits, original authors, applicable licenses, adapted components, and Clyth-specific modifications. |
| [ExternalLicenses.json](ExternalLicenses.json) | Canonical machine-readable external licensing records, including applicable license texts and copyright notices. |
| [ExternalLicenses.md](ExternalLicenses.md) | Generated human-readable representation of the external licensing records. |

Applicable upstream license terms and copyright notices remain in effect for their respective components. Retain original notices and the generated `.licenses.json` when redistributing compiled modules or applications. Run `python3 scripts/render-licenses.py --check` to verify the local inventory. The [source and packaging audit](licenses/AUDIT.md) describes the source inventory and release checks.


### Upstream Acknowledgment & Maintenance Responsibility

Clyth gratefully acknowledges the original developers, maintainers, and contributors whose open-source implementations have contributed to the development of its compiler, standard library, and package ecosystem.

Where an upstream implementation has been ported, translated, or adapted into Clyth, the resulting implementation is independently developed and maintained by the Clyth project. These adaptations are not official upstream releases and do not imply endorsement, affiliation, or maintenance responsibility on the part of the original developers.

Bug reports, feature requests, performance concerns, and support requests specific to Clyth implementations should be directed to the respective Clyth repository rather than to the original upstream maintainers.

All applicable upstream copyrights, licensing terms, and implementation provenance are preserved and acknowledged.


