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

# Clyth v1.1.0

Clyth is a systems programming language that compiles to native code. I wanted to keep the parts of C I enjoy and let the compiler figure out when to free an object. Kite, the compiler’s ownership and optimization engine, checks which objects a program can still use and where to run their cleanup code.

## Copying and borrowing

If you assign a vector to a second name and change the first score, what happens to the original? Try this in a new project. Run `clyth new scores`, change into the `scores` directory and replace `main.clyth` with this program.

```clyth
int32 main() {
    Vector<int32> scores = [5];
    Vector<int32> editor = scores;
    Vector<int32> snapshot = scores.deepCopy();
    editor[0] = 12;
    emitNumber(scores[0]);
    emitByte(32);
    emitNumber(editor[0]);
    emitByte(32);
    emitNumber(snapshot[0]);
    emitByte(10);
    return 0;
}
```

Run `clyth build && ./app`. It prints **`5 12 5`**. The numbers show the original score, the editor’s score and the saved snapshot, in that order.

New projects, standalone files and older projects without a setting use **copy-by-default**. When a type supports copying, ordinary assignment gives you an independent value. For Rust-style explicit borrowing, change the editor declaration to `Vector<int32> editor = view scores;`. Now the edit changes the original too. The program prints **`12 12 5`**. The snapshot stays at 5 because `deepCopy()` creates a separate vector.

**Share-by-default is experimental.** If you’ve used Java or C# reference types, this will feel familiar. Restore the original program and set `ModuleSemantics` in the existing `Build` section of `project.json`.

```json
{
  "Build": {
    "ModuleSemantics": "share-by-default"
  }
}
```

Rebuild. The compiler prints warning `CLY3302`, and the program prints **`12 12 5`**. Here `editor = scores` gives the same vector another name. Use `"copy-by-default"` to switch back. Numbers, booleans, counted strings and fixed arrays keep value semantics in either mode.

A module can override the project setting. Imported modules keep their own behavior. In copy mode, use `view<T>` for borrowed parameters and results. In share mode, Kite can infer the borrow for a helper that edits a vector and returns it. An explicit view can still allow writes.

[Run both vector examples](compiler/development/architecture/examples/returned-views/) · [See which borrows Kite accepts](compiler/development/SHARING_LIMITS.md)

## How Clyth started

I started Clyth nearly five years ago. The v0.5.0 Alpha compiler was written in C++ and used LLVM’s IR construction libraries. I later wrote a bootstrap compiler in Go. Today the compiler is written in Clyth and can compile itself. It generates LLVM IR as text.

I’ve spent months on approaches I eventually scrapped. One of the harder problems was figuring out when two names could safely refer to the same object. For v1.1.0 I kept copying as the default so you can see where a borrow starts.

I started the project before I had access to AI coding tools. I’ve used them extensively since then to implement ideas, review changes and test the compiler.

## v1.1.0 benchmarks

The [benchmark guide](https://mali5820k.github.io/clyth-docs/docs/benchmarking.html#workloads) explains what each test times. On December 27 the v1.1.0 SDK sustained **244,893 HTTP/1.1 requests/s** over 15 minutes. Its median over five one-minute HTTP/2 runs was **293,128 requests/s**. Both tests used plaintext loopback connections and a 13-byte response. See the [matched release comparison](https://mali5820k.github.io/clyth-docs/docs/benchmarking.html#matched-http2) for hardware context, variation and limitations.

### Published v1.0.0 benchmarks

[![Clyth V1.0.0 benchmark highlights](assets/presentation/release-overview.svg)](https://mali5820k.github.io/clyth-docs/docs/benchmarking.html)

The results shown here come from the benchmark campaign documented in [Performance](#performance).

[Explore the benchmarks](https://mali5820k.github.io/clyth-docs/docs/benchmarking.html) · [Read the release presentation (PDF)](assets/presentation/Clyth-V1.0.0.pdf)

## Getting started

Download the [Linux SDK](https://github.com/mali5820k/Cobralyth/releases) for your machine and the accompanying `SHA256SUMS`. The portable archives support x86-64 and ARM64. ARM64 was tested under emulation. The desktop debugger, RPM and DEB packages are available on x86-64.

On Linux x86-64, run these commands in the download directory. On ARM64, use `aarch64` in the archive name.

```sh
archive=clyth-1.1.0-linux-x86_64.tar.gz
grep -F "  $archive" SHA256SUMS | sha256sum --check --strict - &&
    tar -xzf "$archive"
export PATH="$PWD/clyth-1.1.0/bin:$PATH"
clyth version
```

Keep the extracted directory together. It contains the compiler, standard library, native toolchain, editor tools, package manager and debugger. See the [installation guide](https://mali5820k.github.io/clyth-docs/docs/getting-started.html) for package installation and the [v1.0.0 instructions](compiler/distribution/INSTALL.md) for the earlier release.

### Hello, world!

Save this as `main.clyth`. The built-in text output needs no import.

```clyth
int32 main() {
    emitText("Hello, world!\n");
    return 0;
}
```

```sh
clyth build main.clyth -o hello
./hello
```

```text
Hello, world!
```

The [original bootstrap example](examples/hello/main.clyth) shows the lower-level byte stream operations supported by v1.0.0.

## Ownership and the compiler

In share mode, suppose `other` still refers to the original vector. In this local example, setting `scores = null;` leaves `other` usable. Kite keeps one cleanup for the vector. In copy mode, an explicit view alone cannot keep an object alive after its owner is cleared. Clearing the vector’s elements with `scores.clear()` is a different operation and can invalidate views of those elements in either mode.

Both modes use compiler-directed storage placement and deterministic cleanup. An explicit transfer moves the responsibility for cleanup. There is no tracing garbage collector. Native interoperability still requires respecting the external ABI and its lifetime contracts.

See the [LAEC-OG walkthrough](https://mali5820k.github.io/clyth-docs/docs/laec-og.html) for branch decisions, custom destructors and loop-carried borrows. The [local examples](compiler/development/SHARING_LIMITS.md) include both a safe loop outside the current proof and a read from a removed element.

The [ownership conformance example](tests/conformance/value-view.clyth) uses copy mode.

```clyth
// Copy-by-default project or standalone source file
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

After the transfer, `moved` owns the vector. Writing 42 through `observed` changes `moved[0]`. The independent copy still holds 20.

Kite is the semantic analysis and optimization engine. It operates on Core IR, with LAEC-OG (Lifetime-Aware Entanglement & Cleanup — Ownership Graph) resolving ownership and cleanup before LLVM lowering. For example, Kite can remove a copy when it can prove the program will never observe the difference.

```text
Clyth source
    → Frontend and typed Core IR
    → Kite optimization and ownership preparation
    → LAEC-OG resolution and cleanup verification
    → Ownership-resolved Core IR
    → LLVM IR
    → Native executable (Zig/LLVM, musl, mimalloc)
```

The standard library provides native collections, strings, sorting, hashing, JSON, filesystem operations, basic networking and pthread-backed Clythroutines. See the [conformance guide](compiler/CONFORMANCE.md) and [language documentation](https://mali5820k.github.io/clyth-docs/) for the language rules and examples.

### Arrays

Clyth supports fixed-length arrays using either `T[]` or `array<T>`.

```clyth
int32[] scores = [10, 20, 30];
array<int32> copy = scores;

copy[0] = 99;
// scores[0] remains 10.
```

Both declarations represent the same array type and follow the same ownership, copying, and bounds rules. The brackets belong to the type. C-style declarations such as `int32 scores[3]` are not supported. For collections that need to grow or shrink, use `Vector<T>`.

See the [array example](examples/array-types/main.clyth) for more.

### Native floating point

Use `float32` for single precision and `float64` for double precision in either mode. The compiler lowers arithmetic and square roots to LLVM operations. Choose a width explicitly when mixing them.

```clyth
int32 main() {
    float32 scale = 0.5f32;
    float64 distance = floatSqrt(3.0 * 3.0 + 4.0 * 4.0);
    if (distance * cast<float64>(scale) != 2.5) { return 1; }
    return 0;
}
```

## Performance

I wanted to know how close Clyth could get to C and C++ using the collections and tools that come with the SDK.

The benchmarks use Clyth's standard library and default production compiler configuration at the time of measurement. The suite covers Clyth, C, C++, Rust, Go, Java, C# and JavaScript. It measures C# with JIT and Native AOT separately. Matched native comparisons are kept separate from idiomatic library and framework comparisons.

### Archived v1.0.0 charts

![Warm-kernel performance heatmap](assets/presentation/language-heatmap.svg)

![Complete Vector lifecycle throughput](assets/presentation/vector-lifecycle.svg)

The matched HTTP/2 throughput intervals overlap. The Vector lifecycle chart represents a single four-second observation per implementation, not long-duration stability. Cold runs and unsupported workloads are included in the benchmark explorer.

[<img src="assets/presentation/cover.png" width="340" alt="Clyth V1.0.0 release presentation cover">](assets/presentation/Clyth-V1.0.0.pdf)

[Open the complete release presentation (PDF)](assets/presentation/Clyth-V1.0.0.pdf).

See the [benchmark guide](benchmarks/README.md) and [campaign methodology](benchmarks/CAMPAIGNS.md). Running the suite produces local results in `benchmarks/results/`. The figures above come from campaign `suite-20261207T053010576724Z`, measured before the array syntax frontend update. The campaign receipts identify the exact measured compiler; these are not new measurements of the updated build. The [website campaign explorer](https://mali5820k.github.io/clyth-docs/docs/benchmarking.html) provides the matching imported evidence.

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

[Run the v1.1.0 benchmark campaign](benchmarks/CAMPAIGNS.md) from the source checkout. After `./build.sh`, run `./benchmark.sh smoke` to check Vector, HTTP/1.1 and HTTP/2 using the locally built SDK. Set `CLYTH_BENCH_SDK` only to select a different complete SDK.

## Developer tools and packages

**CDB (Clyth De-Bugger)** provides native source stops, a terminal inspector and a desktop workbench. The desktop displays recorded execution, locals, threads and ownership transitions. Use **Track** to follow a variable and the slider to revisit an observation. The SDK includes the X11/GLX backend and font atlas. Wayland supports shared memory out of the box and hardware acceleration with a compatible musl EGL runtime. See the [v1.1.0 workshop](compiler/development/architecture/cdb-workshop.md).

![CDB graphical workbench inspecting a recorded invoice](assets/presentation/cdb-workbench.png)

*CDB tracking the invoice total and quantity during a recorded ownership transfer.*

### Using the SDK

Use `clyth new report` to create a project. Inside the new directory, `clyth check` checks the source and `clyth build` creates `./app`. You can also call `clythc` and `clythp` directly.

Strings, `Vector`, `List`, `Map` and `Set` need no imports. The SDK includes [17 modules](clyth-stdlib/README.md) that you can import offline. This program reads a name from a TOML string and prints `Orbit`.

```clyth
import clyth-parsers
import clyth-logging

int32 main() {
    TomlDocument app = new TomlDocument("name = 'Orbit'");
    stdout.println(app.value("name"));
    return 0;
}
```

Import `clyth-http` for HTTP. HTTPS uses OpenSSL. To call OpenSSL directly, import `c-openssl`. The `c-crypto` module exposes Mbed TLS and Monocypher bindings. The separate native `clyth-tls` implementation has no independent professional audit. A failed HTTPS connection never falls back to a different provider.

### External packages

The [package registry](https://github.com/mali5820k/clythp-public-registry) is for dependencies outside the SDK. To use it, add its index to the sources in `~/.clythp.json`.

```json
{
  "schemaVersion": 1,
  "sources": [
    {"index": "https://raw.githubusercontent.com/mali5820k/clythp-public-registry/main/clyth-repo-store.json"}
  ]
}
```

Run `clyth install NAME` for an external package. For a shared project, run `clyth lock NAME`, commit `clyth.lock` and run `clyth sync clyth.lock` on each machine. Use `clythp --offline verify clyth.lock` before an offline rebuild. SDK imports leave the lock alone. For manual builds, pass `--no-packages` and explicit `--module` bindings.

## CDB and command-line applications

Run `cdb-desktop --demo invoice-session` to build the invoice recorder and open its source, ownership history, breakpoints and timeline. Replay checks the same input. Branching changes the input in a separate recording. Use `cdb tui invoice-session/ordinary.cdbt --at 13` for terminal navigation with arrows, mouse, tabs and a step prompt. Use `cdb explore invoice-session/ordinary.cdbt --once` for a pipe. Import `clyth-cli` for the same reusable panels, lists, focus controls and input events on Linux.

Build with `clyth build --debug main.clyth -o app` and run `cdb run ./app`. The Linux x86-64 CLI and TUI are standalone. The application includes entry source by default. Opt out with `--no-source`. Set `breakpoint add entry main`, inspect `breakpoints` and type `start`. Add a computed value with `variable add sum (x + y)` or stop on a condition with `variable --cond_stop add atTen if (x == 10)`. See `help` for commands. This path reads prepared scalar observations. It uses a Linux adapter and the Clyth command loop without a runtime SDK, GDB or Python dependency.

Use `cdb --record session.cdbt run ./app` with a new filename. Use `cdb replay session.cdbt` for recorded observations. The file can contain source and application data. For stops inside an import, add `--debug-module NAME` to the debug build. A live prompt pauses the program. Other threads display their last recorded values. The desktop compatibility path below still needs Python, its source and receipt. Use `cdb-debug --gdb PROGRAM` for foreign code.

Use `cdb-debug --gui --line 11 ./quote` or `cdb-debug --tui --line 11 ./quote` for live stepping in the workshop. Both inspect the worker at its current stop and let you browse earlier observations. The desktop can enable and disable prepared breakpoints. The SDK starts an inspector for each pause. Return to the latest observation to resume. The program’s standard output is suppressed in these views.

For an ordinary optimized executable use `cdb-build-debug native.clyth --symbols --watch 19:units --watch 21:due -o quote-opt`. CDB now considers complete statements automatically, follows checked calls across LLVM blocks and emits debug information for selected integer variables. Use `cdb-debug --lines quote-opt` and `cdb-debug --resolve quote-opt ADDRESS`. A constant can be shown directly. A register location needs the matching process state to determine its value. Optimized code may lose an entire statement. Keep the matching `.debug` and `.cdb.json` files privately. The Linux x86-64 builder requires Python 3.11+, compatible LLVM utilities and readelf. See `share/clyth/examples/cdb-workshop/README.md` in the installed SDK.

## Building from source

### Build the complete v1.1.0 SDK

From a Linux x86-64 checkout, run the following in Bash. You do not need a Clyth installation, a registry checkout or a Git submodule.

```sh
./build.sh
export PATH="$PWD/dist/clyth-1.1.0/bin:$PATH"
clyth --version
clyth new hello
(cd hello && clyth build && ./app)
```

Expect `Clyth v1.1.0` and `Hello, world!`. The build includes the compiler, 17 standard modules, CLI, package manager, debugger and editor tools. Keep the whole `dist/clyth-1.1.0/` directory together when moving it. The separate `dist/clythc` is the frozen v1.0.0 **build host**.

Install Python 3.12+, Go 1.23+, Bash, GNU build tools (including Make, patch, binutils, coreutils, findutils, grep and tar), file, xz, zip, Perl, LLVM with `opt` and `ld.lld`, and curl with CA certificates. Linux Landlock ABI 3+ is needed for the isolated bootstrap. The first build downloads the checksum-verified v1.0.0 tool archive. The repository carries the matching standard library source and pinned Zig toolchain. See the [build guide](compiler/development/README.md) for offline builds and the [standard library guide](clyth-stdlib/README.md) for module imports.

### Preparing optional v1.0.0 package sources

The older v1.0.0 workflows and the full source license audit need the archived inputs below. Skip it for the v1.1.0 compiler build and SDK-based benchmarks.

```sh
python3 -B scripts/prepare-official-sources.py
```

This restores ignored build inputs from checksum-pinned GitHub package releases. The pinned integration-source archive supplies SDK-specific fixtures, build adapters and notices. Place `clyth-1.0.0-integration-sources.tar.gz` in `.build/official-sources/` or pass `--sdk-source PATH`. Use `--offline` with the populated cache for repeat builds. Preparation runs outside benchmark timing. Applications installed from the SDK can use clythp directly.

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

### Install the v1.0.0 bootstrap release from source

Build the versioned RPM, Debian package, relocatable binary tarball and source archive with `python3 -B scripts/package-release.py`. All binary formats use the same qualified x86-64 Linux SDK. The [distribution guide](compiler/distribution/INSTALL.md) covers build prerequisites, verification, installation, upgrade and removal. For an installation from the checkout, run `./install.sh` to install the standalone compiler in `~/.local`.
Use `PREFIX=/absolute/path ./install.sh` for a separate installation. Add
the prefix’s `bin` directory to your PATH. Run `./uninstall.sh` with the same
prefix to remove the selected installation.

## Repository map

| Path | Contents |
|---|---|
| `compiler/seed-go/`, `compiler/bootstrap-lib/` | Minimal Go seed and its pinned bootstrap prelude |
| `compiler/frontend/` | Current v1.1.0 Clyth compiler, Kite ownership analysis, optimization and LLVM emission |
| `compiler/selfhost/`, `compiler/cli/`, `compiler/build/` | Frozen v1.0.0 host sources and bootstrap support |
| `compiler/development/` | v1.1.0 compiler changes, qualification suites, SDK staging and release tooling |
| [`clyth-stdlib/`](clyth-stdlib/) | Source for the v1.1.0 prelude and all 17 modules. The RPM, DEB and portable SDK ship the same library. |
| `stdlib/`, `runtime/` | Pinned host library and native runtime inputs. The v1.1.0 build prepares its target separately. |
| `lsp/` | Editor-independent language server and editor configurations |
| `packages/native/` | Optional module build inputs and independently linked examples, restored where needed by the preparation script. |
| `ecosystem/`, `packages/incubator/` | [Optional developer tools and source packages](ecosystem/README.md), with build and qualification instructions; remote package inputs are prepared as needed |
| `tests/` | Native execution, language, ownership, module, failure-injection, benchmark publication and release evidence |
| `benchmarks/` | Benchmark applications, measurement harness and the published performance record |
| `scripts/`, `compiler-support/` | Maintained toolchain wrappers, ABI auditing, release verification and pinned SDK payload |
| `third-party/`, `licenses/` | Vendored sources, dependency checksums and attribution |
| `historical/` | Source-only compiler recovery archives, earlier campaigns and ownership models |
| `dist/`, `.build/` | Installed SDK and local build products |
| `artifacts/` | Local files for the GitHub release, including the source archive and checksums |

`compiler/seed`, `compiler/stdlib` and `compiler/conformance` retain their old names as relative links. The root build consumes the canonical paths. `module-src/runtime` preserves frozen translation references used for differential tests. Historical scripts, editor tooling and SDK payloads have separate entrypoints and lifecycles.

## Release boundaries and contributing

The [ownership tests](compiler/development/architecture/SHARING-QUALIFICATION.md) cover the v1.1.0 compiler. The [v1.0.0 test guide](tests/release/README.md) describes the earlier release. The v1.1.0 SDK uses [OpenSSL 4.1.1](compiler/development/architecture/openssl/README.md) for the HTTPS transport. Serial tests used pseudo-terminals and an emulated UART. Physical Raspberry Pi and serial hardware remain unverified. ThinLTO stays off by default. The [linking guide](compiler/distribution/LINKING.md) explains why. CDB replay is not arbitrary reverse native execution. Editor navigation and semantic error recovery also have documented limits.

If you are interested in contributing, I would love to see what you build with Clyth. A small reproducer, expected behavior and a regression fixture are especially helpful when reporting compiler issues. The [diagnostics guide](compiler/DIAGNOSTICS.md) explains diagnostic codes and optimization remarks; the [conformance guide](compiler/CONFORMANCE.md) describes the supported language behavior.

Useful checks from a built checkout follow. For the license audit, first [prepare the pinned v1.0.0 inputs](#preparing-optional-v100-package-sources). The audit reads the archives locally. To reuse a separate cache, pass `--cache /path/to/official-sources --sdk-integration /path/to/clyth-1.0.0-integration-sources.tar.gz` to `scripts/audit-licenses.py`.

```sh
dist/clyth-1.1.0/bin/clythc check tests/conformance/value-view.clyth
./scripts/test-lsp.sh
python3 -B scripts/audit-licenses.py
# After a benchmark campaign, or point CLYTH_BENCH_RESULTS at the smoke output
python3 -B -m unittest discover -s tests/benchmarks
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



### Building for ARM64 on Linux x86-64

To build the ARM64 SDK from source as well, install `qemu-aarch64-static` and `llvm-objcopy`. Supply the official Zig 0.16.0 ARM64 Linux archive. The build checks its digest before use. Choose a fresh ARM64 output directory.

```bash
./build.sh --arm64-zig zig-aarch64-linux-0.16.0.tar.xz --arm64-out dist/clyth-arm64
python3 -B compiler/development/architecture/cross-aarch64.py \
    --host-sdk dist/clyth-1.1.0 --target-sdk dist/clyth-arm64 main.clyth -o app-arm64
qemu-aarch64-static ./app-arm64
```

Use a 64-bit Linux system on a Raspberry Pi 4. This path builds standalone programs with the bundled modules. The 32-bit ARM OpenSSL adapter is tested separately from the 64-bit SDK.

To export a completed local benchmark run and rebuild the static site, use `./benchmark.sh export --id RUN_ID --export-dir ../clyth-docs`. The [campaign guide](benchmarks/CAMPAIGNS.md) covers the endurance results and validation.
