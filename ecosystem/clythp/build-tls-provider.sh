#!/usr/bin/env bash
# SPDX-FileCopyrightText: 2022 Muhammad H. Ali (mali5820k)
# SPDX-License-Identifier: MIT
# Optional interim TLS boundary. Compile the pinned source against the same
# musl target used by Clyth. Nothing is installed on the host.
set -Eeuo pipefail
root=$(cd -- "$(dirname -- "$0")/../.." && pwd)
out=$(realpath -m -- "${1:?supply a build directory}")
sdk=$(dirname -- "$(dirname -- "$(realpath "${CLYTHC:-$root/dist/clythc}")")")
tarball="$root/third-party/h2o-bench/openssl-3.5.9.tar.gz"
hash=796831ec533bf41998eaaee9d632d921b8a69f57394fa4086ff01a941113d26d
test "$(sha256sum "$tarball" | cut -d' ' -f1)" = "$hash"
key=$(printf '%s\n' "$hash" "$(sha256sum "$0" | cut -d' ' -f1)" "$(sha256sum "$sdk/libexec/zig-c.sh" | cut -d' ' -f1)" "$(sha256sum "$sdk/libexec/resolve-zig.sh" | cut -d' ' -f1)" | sha256sum | cut -d' ' -f1)
if [[ -f "$out/$key.receipt" ]] && (cd "$out" && sha256sum --status -c "$key.receipt"); then exit 0; fi
mkdir -p "$out"
tar xf "$tarball" -C "$out"
cd "$out/openssl-openssl-3.5.9"
export ZIG_LOCAL_CACHE_DIR="$out/zig-local" ZIG_GLOBAL_CACHE_DIR="$out/zig-global"
# Configure expects CC to be one executable, including in directories with spaces.
printf '#!/usr/bin/env bash\nexec %q "$@"\n' "$sdk/libexec/zig-c.sh" > "$out/cc-wrapper"
chmod +x "$out/cc-wrapper"
export PATH="$out:$PATH" CC=cc-wrapper LC_ALL=C TZ=UTC SOURCE_DATE_EPOCH=1795910400
./Configure linux-x86_64 no-shared no-tests no-apps no-docs no-module no-dso no-comp no-legacy no-zlib --libdir=lib --prefix=/ --openssldir=/etc/ssl
make -j"${JOBS:-6}" build_libs
make "DESTDIR=$out/prefix" install_dev
(cd "$out"; sha256sum prefix/lib/libcrypto.a prefix/lib/libssl.a > "$key.receipt")
