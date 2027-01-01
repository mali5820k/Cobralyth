# Bounded packet view

This demo builds two separate Clyth modules. The `packet` module defines the owner. The `reader` module exports `payload` and Kite infers that the result borrows `packet.bytes`. The returned view retains the bounds of the byte vector and borrows the owned field. Updating the unrelated status field leaves the view usable. Clearing the packet owner invalidates it.

## Prerequisites

Use a Linux x86-64 checkout containing the v1.1.0 sources. You need the qualified **Clyth 1.0.0 portable Linux SDK** archive, Python 3.11 or newer with Linux memfd sealing support, Bash, GNU coreutils, findutils, grep, and tar, GNU patch, `file`, and binutils (`ar` and `readelf`). The archive supplies the pinned Zig toolchain. The commands need no elevated permissions, compiler bootstrap, or network access after obtaining the archive. Obtain `clyth-1.0.0-linux-x86_64.tar.gz` from the Cobralyth V1.0.0 release.

## Reproduce from the checkout root

Set `SDK_ARCHIVE` to the absolute path to the downloaded archive and run this block in Bash. It extracts only the pinned compiler payload, creates a fresh v1.1.0 frontend, and builds both modules from source.

```bash
set -euo pipefail
: "${SDK_ARCHIVE:?Set SDK_ARCHIVE to the absolute path of the portable SDK archive}"
printf '%s  %s\n' d4878ce9e9561f3ea0053dedd58e72c6c5911d37b2f70994898488b453c83292 "$SDK_ARCHIVE" |
    sha256sum --strict -c -
mkdir -p "$PWD/.build"
out=$(mktemp -d "$PWD/.build/packet-demo.XXXXXXXX")
pin=$(cat compiler/production-release.txt)
tar -xzf "$SDK_ARCHIVE" -C "$out" "clyth-1.0.0/lib/clyth/releases/$pin"

python3 -B compiler/development/architecture/build.py --portable-sdk "$out/clyth-1.0.0" |
    tee "$out/architecture.log"
clythc="$(tail -n 1 "$out/architecture.log")/clyth-experimental/bin/clythc"
demo=compiler/development/architecture/demo

"$clythc" build-module "$demo/packet.clyth" --name packet -o "$out/packet.cmod"
"$clythc" build-module "$demo/reader.clyth" --name reader \
    --module "packet=$out/packet.cmod" -o "$out/reader.cmod"
bindings=(--module "packet=$out/packet.cmod" --module "reader=$out/reader.cmod")

"$clythc" build "$demo/main.clyth" "${bindings[@]}" -o "$out/demo"
"$out/demo" | tee "$out/output.txt"
test "$(cat "$out/output.txt")" = "Payload bytes: 52 18"

if "$clythc" build "$demo/expired.clyth" "${bindings[@]}" -o "$out/expired" 2>"$out/expired.txt"; then
    echo "Expected the expired view to fail compilation" >&2
    exit 1
fi
cat "$out/expired.txt"
grep -Fq "error[CLY2101]: 'bytes' refers to an object that no longer exists." "$out/expired.txt"
test ! -e "$out/expired"

python3 -B tests/release/publication/check-frozen-inputs.py
printf 'Demo evidence: %s\n' "$out"
```

The working executable exits successfully and prints:

```text
Payload bytes: 52 18
```

The failing version sets `packet = null` before printing. The compiler exits unsuccessfully and reports:

```text
error[CLY2101]: 'bytes' refers to an object that no longer exists.
```

The diagnostic points to the indexed read and shows the view binding and owner release as related locations. The demo requires the v1.1.0 compiler built by these steps.
