# Installed package application qualification

These fixtures create ordinary source projects, resolve and sync their pinned source packages with the installed `clythp`, and compile with the installed `clythc`. Each build retains its emitted notices and an ELF dependency report. The protocol checks use real loopback listeners. The serial test uses a Linux pseudo-terminal. A temporary test CA authenticates the peer for each TLS test run. The native server sample uses the separate OpenSSL-backed RSA signing helper.

On x86-64 Linux the fixtures require Bubblewrap with user and network namespaces, Bash, Python 3, OpenSSL, and binutils. From the compiler checkout, prepare the released artifacts as follows. The SDK packaging revision and the sealed source mirror have independent identities.

```bash
release="$PWD/artifacts/v1.0.0"
r=1.0.0-6
mirror=1.0.0-6
d="$PWD/.build/installed-app-qualification"
t="$PWD/tests/release/installed-packages"
mkdir -p "$d"/{installed,store,companion,evidence}
(cd "$release" && sha256sum -c SHA256SUMS)
tar -xzf "$release/clyth-$r-linux-x86_64.tar.gz" -C "$d/installed"
tar -xzf "$release/clyth-source-packages-$mirror.tar.gz" -C "$d/store"
tar -xzf "$d/store/clyth-source-packages-$mirror/supplements/clyth-native-service-tools-0.1.0-x86_64-linux-musl.tar.gz" --strip-components=1 -C "$d/companion"
"$t/isolate.sh" "$d" python3 -B /qualification/qualified-builds.py --sdk '/opt/Clyth SDK' --registry /store --work /projects
"$t/isolate.sh" "$d" python3 -B /qualification/exercise.py --work /projects --companion /companion
```

The isolated build has a fresh home, an empty system configuration directory and access only to system tools, the installed SDK, the offline source registry, the fixture inputs, and its output directory. The SDK is mounted at a path containing a space. Results and application license sidecars remain under `$d/projects`. An individual runtime fixture can be repeated with `--only NAME`.

To build the separate musl graphics presenter from its distributed upstream source bundle and the supplied pinned SDL2 link input, run the following command after the ordinary projects have built.

```bash
"$t/isolate.sh" "$d" python3 -B /projects/graphics/.clythp/current/graphics@0.1.0/build-presenter.py \
  --compiler '/opt/Clyth SDK/bin/clythc' \
  --musl-sdl-so '/opt/Clyth SDK/lib/clyth/cdb-desktop/lib/libSDL2-2.0.so.0' \
  --out /projects/graphics/presenter
```

The optional real-window check requires ImageMagick on the host and an x86-64 Alpine root with Xvfb, xdotool and xwd under `$d/x11/base`. Qualification used Alpine 3.22.8, Xvfb 21.1.19-r0, xdotool 3.20211022.1-r1 and xwd 1.0.9-r2. Run `"$t/graphics-windows.sh" "$d"` to exercise the installed SDK presenter and the independently rebuilt presenter. Screenshots and native renderer logs appear under `$d/evidence/windows/`. No physical monitor is required.
