# Install the Clyth 1.0.0 SDK

The V1.0.0 SDK targets x86-64 Linux. The RPM, Debian package and portable archive carry the same compiler, native toolchain, standard library, LSP, editors, CDB and clythp. The driver requires Bash, Python 3.11+, GNU coreutils, findutils, grep, file and binutils. The SDK builds static musl applications with mimalloc. Authenticate the release manifest through your distribution channel. These staged packages are unsigned.

## Portable installation

From the directory containing the release downloads, run:

```sh
sha256sum --strict -c SHA256SUMS
mkdir -p "$HOME/SDKs/Clyth release"
tar -xzf clyth-1.0.0-linux-x86_64.tar.gz -C "$HOME/SDKs/Clyth release"
export SDK="$HOME/SDKs/Clyth release/clyth-1.0.0"
export PATH="$SDK/bin:$PATH"
clythc --metadata
printf 'int32 main() { return 0; }\n' > hello.clyth
clythc build hello.clyth -o hello
./hello
```

Keep the entire tree together when moving it. To upgrade, extract into a new directory and update PATH. To uninstall, remove that PATH entry and delete the extracted SDK. Keep project files outside the SDK.

## System packages

| Operation | Debian or Ubuntu | Fedora |
|---|---|---|
| Install or upgrade | `sudo apt install ./clyth_1.0.0_amd64.deb` | `sudo dnf install ./clyth-1.0.0.x86_64.rpm` |
| Remove | `sudo apt remove clyth` | `sudo dnf remove clyth` |

The system prefix is `/usr`. Binaries live in `bin/`, the pinned compiler in `lib/clyth/releases/`, editor bundles and standard-library source in `share/clyth/`, and notices in `share/licenses/clyth/` and alongside private components. User projects, locks and editor settings reside outside the installation. A minimized container with a dpkg policy that excludes documentation needs path-include rules for `/usr/share/doc/clyth` and `/usr/share/doc/clyth/*` for a full inventory verification.

## Debug a recording

Set `SDK=/usr` for a system installation or use the extracted prefix. Start in a writable project directory:

```sh
cp "$SDK/share/clyth/examples/cdb-workshop/invoice.clyth" .
clythc build invoice.clyth --module "cdb=$SDK/share/clyth/modules/cdb.cmod" -o invoice
./invoice ordinary.cdbt 4
cdb timeline ordinary.cdbt
cdb-desktop --check
cdb-desktop ordinary.cdbt invoice.clyth 66 --source invoice.clyth \
  --recorder ./invoice --output five.cdbt
```

The graphical inspector requires an accessible X11 display or XWayland session. The private musl loader, SDL2, software OpenGL implementation and fonts ship with CDB. Tool dependencies are resolved relative to its installation, including in paths with spaces. Remote access and a separate GUI package installation are unnecessary. Semantic replay and changed-input branching require a compatible recorder explicitly chosen by the developer. The desktop reads recorded observations. Live native breakpoints and stepping use `cdb-build-debug` and `cdb-debug`, which require host LLVM tools and GDB. The full workshop, including command transcripts and a separate native program, is in `share/clyth/examples/cdb-workshop/`.

## Standard library and official packages

The standard library covers collections, strings, sorting, hashing, JSON, files, basic networking and concurrency. H2O, the HTTP framework, GUI, graphics, TLS, crypto and serial are independent source packages. Prelinked copies needed by CDB and clythp are private to those tools. clythp verifies local objects immediately after installation and uses its qualified static OpenSSL transport with the host CA store for HTTPS. The native TLS preview remains experimental.

Download `clyth-source-packages-1.0.0-7.tar.gz` for the complete offline ecosystem. Its separate SHA256SUMS, qualified-packages.json and notices identify supported versions, dependencies, companion binaries and qualification limits. Users can also download a single source package, run `clythc build-module DIRECTORY --name NAME -o NAME.cmod`, and supply `--module NAME=NAME.cmod` when building consumers. Include the corresponding license companions with redistributed binaries. Package registration and remote release publication are separate operations. The official registry repository is `mali5820k/clythp-public-registry`. Installation over the public Internet requires its index and release assets to have been published.

The [linking guide](LINKING.md) describes which inputs participate in code generation and the ThinLTO qualification decision.

## Compile with installed packages

Run the following from a writable project directory with the installed SDK on PATH. For an offline installation, set `store` to the extracted ecosystem mirror.

```sh
clythp --registry "$store/clyth-repo-store.json" lock web@0.1.1
clythp --offline --registry "$store" sync clyth.lock
clythc build .clythp/current/web@0.1.1/examples/hello.clyth -o hello-http
./hello-http
```

After publication, configure the index under `sources` in `~/.clythp.json`. Then use `clythp lock web@0.1.1` and `clythp sync clyth.lock`. Commit the lock with the application. To rebuild offline, repeat the compiler command. The installed driver verifies the locked source and original notices, builds the modules in dependency order and supplies their bindings to the qualified compiler. Verification uses the immutable installation identified by the lock even if another install changes `.clythp/current`. Prefer a project-owned source path or `@NAME` for an executable source package when building across upgrades. Ordinary HTTP applications require no extra linker flags.

Use `--package-dir DIRECTORY` and `--package-lock FILE` for nondefault locations. With no project lock, the driver uses the default store's selected lock if present. Use `--no-packages` for a standalone build in such a directory. The distribution launcher adds package discovery to build, check, emit-llvm and build-module. The bootstrap driver remains independently usable with explicit module bindings. Optional service supervisors, device helpers, certificate signers and graphical presenters have separate runtime requirements documented with their packages.

## Reproduce and verify

Start from the compiler source distribution. Bootstrap requires Go and the Linux Landlock ABI documented in `compiler/BOOTSTRAP.md`. Packaging additionally uses Perl, make, GNU tar, gzip, XZ, rpmbuild and dpkg-deb with root-owner-group support. The desktop build inputs and source material are pinned under `compiler/distribution/desktop-runtime/`. Place the checksum-pinned `clyth-sdk-desktop-1.0.0-4-x86_64-linux-musl.tar.gz` download under `dist/artifacts/optional/`, stage the reconstructed tree at `.build/package-release/desktop`, or pass its path using `--desktop`. The package builder checks the entire tree before use.

```sh
./build_bootstrapped_binary.sh
./scripts/package-lsp.sh
python3 -B scripts/verify-release.py
python3 -B scripts/package-release.py
(cd dist/artifacts/v1.0.0 && sha256sum --strict -c SHA256SUMS)
python3 -B tests/release/check-distribution.py dist/artifacts/v1.0.0/manifest.json \
  --prefix "$SDK" --receipt local-verification.json
```

A build host can set `DPKG_DEB` to a trusted containerized dpkg-deb executable. Official package sources and repository drafts have a separate release pipeline. The compiler maintainer source archive includes build and test inputs for producing the tools. Binary SDK users download only the core SDK. Each revision has an immutable inventory and archive checksums. Reproduce historical revisions from their own source archives.
