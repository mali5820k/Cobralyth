# clythp source packages

The native package manager builds with the production self-hosted Clyth compiler. Clyth implements the CLI, dependency resolver, content addressing, package publication, stored-ZIP encoding and validation, licensing, installation transaction ordering, and HTTP/1 registry client. A static musl adapter supplies filesystem primitives and advisory locks. Both executables use the SDK allocator. The default build uses a separately identified static OpenSSL 3.5.9 channel for authenticated TLS. OpenSSL supplies the handshake, certificate verification and encrypted byte stream. It remains an interim dependency pending independent qualification of a native Clyth TLS implementation.

## Build the installed closure

From the project directory, run `clythp lock PACKAGE@VERSION` and `clythp sync clyth.lock`. SDK packaging revision 6 discovers that lock for `clythc build main.clyth -o app`. The build runs offline. `clythp verify clyth.lock` independently checks every installed package and prints the verified release directory. This read-only operation also works for an older lock after another version has been selected. Use `--dest DIR` to select an alternate package store. See the [installed SDK guide](../../compiler/distribution/INSTALL.md) for manual bindings, explicit locks and a runnable HTTP example.

## Start with a local JSON registry

The checked-in `examples/local-store/clyth-repo-store.json` indexes the real `digest@0.1.0` release and includes both of its verified objects. Run these commands from the SDK source tree with clythp 0.3 on your path.

```sh
store="$PWD/ecosystem/clythp/examples/local-store/clyth-repo-store.json"
clythp --registry "$store" search
clythp --registry "$store" lock digest@0.1.0 -o digest.lock
clythp --offline sync digest.lock --dest .clythp
dist/clythc build-module .clythp/current/digest@0.1.0 --name digest -o digest.cmod
```

## Multiple sources and GitHub releases

Put a version-1 source list in `~/.clythp.json`. Each entry identifies a JSON index by its absolute local path or HTTPS URL. The official registry uses the GitHub repository `mali5820k/clythp-public-registry` and the root index `clyth-repo-store.json`. Use the HTTPS entry once the reviewed index is published and supply your local path. A raw GitHub URL can use a reviewed commit in place of `main`. The example configuration is also in `examples/clythp.config.json`.

```json
{
  "schemaVersion": 1,
  "sources": [
    {"index": "https://raw.githubusercontent.com/mali5820k/clythp-public-registry/main/clyth-repo-store.json"},
    {"index": "/absolute/path/to/team/clyth-repo-store.json"}
  ]
}
```

`search`, `lock` and `install` combine configured sources before dependency resolution. A duplicate name and version across any two entries is an error, including entries with identical hashes. Different versions of the same name may come from different sources. Dependency and root requirements share the exact, caret and tilde grammar documented below. Locks contain the selected closure in dependency-first order. An unavailable or malformed configured index stops discovery. An explicit `--registry` selects a single source for that invocation and overrides `CLYTHP_REGISTRY`, which in turn overrides the configuration file. Without any of these settings clythp reads the legacy `./registry/index`. Give explicit JSON index paths and URLs the `.json` suffix. Publishing and exporting target the explicit directory, `CLYTHP_REGISTRY`, or `./registry`.

The public index contains one row per release. Each row names its immutable artifact URLs or paths and BLAKE2b-256 digests for the source ZIP and notice bundle. `name`, `version`, `dependencies`, `license` and `compiler` are required. `repository` optionally identifies the independent HTTPS source repository. The compiler requirement accepts an exact version, caret or tilde. This release targets SDK 1.0.0 and omits incompatible releases during resolution. The export command copies `license`, `compiler`, and `repository` from the published package manifest. A legacy manifest without a compiler declaration exports the exact target SDK version. The exported `license` describes the package manifest. Its `noticeComponents` list records each component ID and SPDX expression from the checksum-verified notice asset, including upstream licenses. For example, `digest` carries both the MIT project license and the Monocypher BSD-2-Clause notice. The notice bundle supplies the complete terms and credits. A notice-only package without a package-level license exports `NOASSERTION` and retains the full component licenses.

For a local or HTTPS directory mirror, export relative object paths alongside an existing publication registry.

```sh
clythp --registry ./registry publish ./geometry
clythp --registry ./registry export .
```

For independently hosted releases, collect one release in a local staging registry. Add `"repository": "https://github.com/PUBLISHER/geometry"` and the supported `"compiler"` version or range to its `package.json`. Publish to staging and export against the intended release asset base, replacing the placeholder owner and tag.

```sh
clythp --registry ./release-stage publish ./geometry
clythp --registry ./release-stage export \
  https://github.com/PUBLISHER/geometry/releases/download/v1.0.0 \
  -o ./submission.json
```

Upload the two digest-named files from `./release-stage/objects/` as assets of that package's release. Keep the exact bytes and names. Submit the release row from `submission.json` in a reviewed pull request to the registry's `packages` array. Other package releases can use different repositories, tags and hosts. Both asset fields also accept safe relative paths, resolved against the index location. An HTTPS index can refer only to HTTPS assets. The CLI's `export` command writes a local JSON file.

Persistent HTTPS URLs use public credential-free addresses with no query or fragment. GitHub's temporary signed HTTPS redirect URLs are handled in memory. The source configuration takes only an index address per entry. Future credential references, mirror policy and signed metadata can use a new configuration or index schema version. Registry review and trusted lock distribution establish the initial trust boundary today. Scanning, signatures and authenticated private fetches are future capabilities.

### Portable locks and air-gapped builds

JSON discovery writes a v3 lock containing exact releases, digests, declared dependencies, resolved source and notice locators, license and compiler requirement. Running `sync` reads the lock directly. Its dependency closure and package metadata are validated before the installer selects the new release. Local relative asset paths become absolute in the lock. Remote locators remain portable across machines.

With an existing installation, `--offline sync` verifies the installed objects, sources and notices in place. A fresh installation can read local asset paths recorded in the lock. To carry a lock between machines or install while its HTTPS hosts are offline, copy every locked source and notice object under its digest into a directory named `objects/` and transfer its parent alongside the lock. The directory can combine objects from multiple publishers.

```sh
clythp --offline --registry ./mirror sync clyth.lock --dest .clythp
```

The mirror needs only those object files. After installation, compile the selected sources with the standalone SDK as shown above. A checksum or metadata failure preserves the previously selected release.

## Build, relocate and verify

From a built SDK source tree:

```sh
./ecosystem/clythp/build.sh .build/clythp-release
.build/clythp-release/bin/clythp --version
python3 -B ecosystem/clythp/tests/verify.py .build/clythp-release/bin/clythp --out .build/clythp-validation --https
python3 -B ecosystem/clythp/tests/native-client.py .build/clythp-release/bin/clythp --out .build/clythp-validation
```

The build needs the production SDK, its pinned Zig toolchain, Bash, Python 3.11+, Perl, make, GNU binutils and the checked-in `third-party/h2o-bench/openssl-3.5.9.tar.gz`. It checks the source archive digest before compiling. `CLYTHC` selects an explicit qualified compiler. `CLYTHP_TLS_BUILD` selects a reusable absolute build directory for the TLS provider. Runtime operations execute with an empty executable search path; the test suite additionally uses Python and the openssl command to create a temporary loopback registry.

Move `bin`, `libexec`, `share/licenses` and `LICENSE` together under one prefix. A system symlink to the public executable resolves the companion through `/proc/self/exe`. The full compiler, build tools and network are unnecessary for an offline installation. Keep the generated binary notices and the original OpenSSL source notice archive with redistributed binaries. Use `./ecosystem/clythp/build.sh .build/clythp-local --local-only` for a separate installation that excludes the TLS provider. Confirm its independent local operation with `native-client.py --local-only`.

## Publish and discover

Create a directory with Clyth source files, an ordered `sources.txt`, the original license text in `LICENSE`, and a `package.json` such as:

```json
{
  "name": "geometry",
  "version": "1.0.0",
  "dependencies": ["units@1.0.0"],
  "license": "MIT",
  "credits": ["Geometry contributors"]
}
```

Every member named by `sources.txt` must resolve to a regular Clyth source beneath the package directory. A deterministic, uncompressed source bundle preserves each file name, its exact bytes, the original manifest order, package metadata and the license file when supplied. A package with multiple upstream licenses supplies a complete version-1 `notices.json` component bundle in place of the single-license shortcut. Its original license texts and SHA-256 hashes are validated before publication.

```sh
./ecosystem/clythp/build.sh .build/clythp
export PATH="$PWD/.build/clythp/bin:$PATH"
export CLYTHP_REGISTRY="$HOME/clyth-registry"
clythp publish ./units
clythp publish ./geometry
clythp search geo
# For an immediate installation use: clythp install geometry@1.0.0
clythp lock geometry@1.0.0 -o clyth.lock
clythp sync clyth.lock --dest .clythp
```

The registry is a static directory containing `index` and content-addressed files under `objects/`. Publish locally, then serve that directory over HTTPS to use a remote registry. Select it with `--registry https://host/path` or `CLYTHP_REGISTRY`. The lock contains the complete dependency closure in dependency-first order. A dependency or command-line root accepts an exact version, a caret range or a tilde range. Quote ranges in shell commands, for example `clythp lock 'geometry@^1.0.0' -o clyth.lock`. All bounds use numeric major, minor and patch components.

| Requirement | Accepted versions |
|---|---|
| `units@1.2.3` | Exactly 1.2.3 |
| `units@~1.2.3` | From 1.2.3 up to, but excluding, 1.3.0 |
| `units@^1.2.3` | From 1.2.3 up to, but excluding, 2.0.0 |
| `units@^0.2.3` | From 0.2.3 up to, but excluding, 0.3.0 |
| `units@^0.0.3` | Exactly 0.0.3 |

The resolver visits dependencies in declaration order, tries the highest compatible release first and backtracks if a later requirement conflicts, a dependency is missing, or a cycle prevents installation. Each package name resolves to one exact release for the whole application. Reordering catalog rows leaves the lock identical. Resolving again can select a newer release. Syncing an existing lock always uses the recorded releases and digests.

When using a legacy index, exact-only closures retain the byte-compatible v1 lock format. Publishing the first ranged dependency upgrades the catalog to v2. Use clythp 0.2 or later to read that catalog or a lock containing range declarations. Older clients can still consume their existing exact locks. Prerelease versions, build suffixes, wildcard versions, unions and comparison expressions are outside the supported grammar.

Review or obtain the lock through a trusted channel before syncing. Its digests identify the expected source and full notice bytes. The first lock trusts the selected registry. This preview has no publisher signatures, private registry credentials or remote upload protocol. Objects and catalogs are limited to 32 MiB each.

A successful sync atomically selects `.clythp/current`. Installations sharing a destination serialize through a local lock. A failed new installation leaves the previous selection intact. Resyncing an installed lock rechecks its installed bytes without contacting the registry. Dependencies stay in ordinary source form:

```sh
dist/clythc build-module .clythp/current/units@1.0.0 --name units -o units.cmod
dist/clythc build-module .clythp/current/geometry@1.0.0 --name geometry --module units=units.cmod -o geometry.cmod
dist/clythc build main.clyth --module units=units.cmod --module geometry=geometry.cmod -o app
```

The source manifest and each source file carry notice sidecars. Their content propagates through these public CLI commands. Manually obtaining the same source and notice files works without clythp. To verify the resolver and installer, run:

```sh
python3 -B ecosystem/clythp/tests/verify.py .build/clythp/bin/clythp --out .build/clythp-check --https
python3 -B ecosystem/clythp/tests/native-client.py .build/clythp/bin/clythp --out .build/clythp-check
python3 -B ecosystem/clythp/tests/tls-validation.py .build/clythp/bin/clythp --out .build/clythp-check
python3 -B ecosystem/clythp/tests/ranges.py .build/clythp/bin/clythp --out .build/clythp-check
python3 -B ecosystem/clythp/tests/stores.py .build/clythp/bin/clythp --out .build/clythp-check
python3 -B ecosystem/clythp/tests/crypto-packages.py --cli .build/clythp/bin/clythp --compiler dist/clythc --out .build/clythp-check --https
```

The crypto package gate publishes the six native TLS client modules in a local registry, installs their complete locked source closure, removes the test registry, and rebuilds the example and notices offline. It compares each module archive and the final static executable to the directly sourced build.

The HTTPS gates exercise a temporary trust root, hostname verification, wrong-peer and missing-root rejection, chunked responses and redirects. They require permission to open a loopback socket. The client uses the host CA bundle by default. For a private registry, set `CLYTHP_CA_FILE` to an explicitly trusted PEM bundle. Legacy `CURL_CA_BUNDLE` and `SSL_CERT_FILE` are also recognized; a missing configured trust file fails the request. The client requires TLS 1.2 or newer and verifies the requested DNS name or IP address. Package fetching accepts an HTTP 200 representation and limited HTTPS redirects, validates response framing and enforces the 32 MiB object limit. Proxy traversal, private credentials and remote publishing remain outside this version.

The broker serializes writers, opens package members through directory descriptors without following symlinks, creates files under private staging, and renames the completed selection only after Clyth verifies the entire dependency closure. Already installed packages are content-checked offline. Existing v1 packages, their exact lock identities, and their emitted notices remain usable. The compatibility gate also checks independent byte-for-byte construction against the previous deterministic ZIP and JSON formats.

## Optional package resources

List auxiliary source, scripts, fixtures or manuals in the optional `resources` array in `package.json`. For example, `"resources": ["linux/session.c", "build-helper.sh", "README.md"]` includes the three named files in the checksummed source bundle. Only `sources.txt` controls Clyth module compilation. A resource script arrives as a non-executable regular file. Running it requires an explicit command from the package user after reviewing its contents.

Each package can list up to 256 resource files of at most 4 MiB each, within the existing 32 MiB object limit. Use distinct relative paths inside the package. Symlinks, directory entries, parent traversal, and overlaps with sources, notices or package metadata are rejected. Offline sync verifies installed resource contents, file types and non-executable modes against the locked object.

Publication collects the SDK’s existing adjacent `*.clyth.licenses.json` and `sources.txt.licenses.json` records along with the package notice. Matching records are deduplicated by component identifier. Conflicting records stop publication so the author can reconcile their pinned origin and notices. Installed sources retain the full combined notice for downstream compilation.

### Implementation provenance

Original package policy, HTTP framing, validation and transaction code are MIT-licensed Clyth project work. The package core imports the native Monocypher-derived BLAKE2b-256 and Mbed TLS-derived SHA-256 modules, retaining both scoped notices. The Linux adapter uses original MIT code and the qualified musl/mimalloc ABI. The optional TLS channel links the repository’s verified OpenSSL archive under Apache-2.0. The `openssl` record in the root license registry and `share/licenses/clythp/openssl-original-notices.tar.gz` retain its pinned origin, license and implementation notices.

## Build the revision 3 offline source distribution

The source checkout includes a release builder for the SDK's independent source packages. Give it the qualified clythp executable and production compiler. The optional store directory must be new. It receives the same relocatable tree that the standalone archive contains.

```sh
python3 -B scripts/package-registry.py \
  --cli .build/clythp-release/bin/clythp --compiler dist/clythc \
  --out .build/source-dist/clyth-source-packages-1.0.0-3.tar.gz \
  --store-dir .build/source-dist/registry \
  --receipt .build/source-dist/registry-verification.json
```

The builder collects 17 versioned releases, exports through clythp and reads the final archive back in a separate directory. It compares SHA-256 and BLAKE2b-256 digests, original license text, component IDs, SPDX expressions, source bytes, and each relocated offline closure. It builds the web module with its H2O dependency and the digest module from a standalone ZIP and notice. The installed mirror has examples for offline builds with and without clythp in `README.md`.

Use the installed server qualification to rebuild the experimental TLS example, load the isolated signing helper and validate HTTP/1.1, HTTP/2 and certificate-chain interoperability over loopback.

```sh
python3 -B ecosystem/clythp/tests/server-package.py \
  --cli .build/clythp-release/bin/clythp --compiler dist/clythc --checkout . \
  --registry .build/source-dist/registry --tls-cache .build/clythp-release/.build/tls \
  --out .build/source-dist/server-gate --https
```
