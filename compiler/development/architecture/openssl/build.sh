#!/usr/bin/env bash
# SPDX-FileCopyrightText: 2026 Muhammad H. Ali
# SPDX-License-Identifier: MIT
# Static provider for the SDK target, independent of the build host's libssl.
set -euo pipefail
archive=$(realpath -e "${1:?OpenSSL 4.1.1 release tarball}")
out=$(realpath -m "${2:?output directory}")
driver=$(realpath -e "${3:?SDK zig-c.sh}")
export CLYTH_ZIG_TARGET=${4:?target triple}
case "$CLYTH_ZIG_TARGET" in
 x86_64-linux-musl) arch=linux-x86_64 ;;
 aarch64-linux-musl) arch=linux-aarch64 ;;
 arm-linux-musleabihf) arch=linux-armv4 ;;
 *) echo 'unsupported OpenSSL target' >&2; exit 2 ;;
esac
hash=cb6a1080edd2f71fd0cf785d57df479fe67998aa166151f407cb50e50db8fc62
test "$(sha256sum "$archive" | cut -d' ' -f1)" = "$hash"
mkdir -p "$out"
cd "$out"
tar xzf "$archive"
printf '#!/usr/bin/env bash\ncase "${!#}" in *aes_cbc_vaes_intrinsic.c) if [[ "$CLYTH_ZIG_TARGET" = x86_64-linux-musl ]]; then set -- "$@" -mevex512; fi;; esac\nif [[ -n "${CLYTH_SOURCE_ROOT:-}" ]]; then set -- "-fdebug-prefix-map=$CLYTH_SOURCE_ROOT=/src/clyth" "$@"; fi\nexec %q "$@"\n' "$driver" >cc-wrapper
chmod +x cc-wrapper
export PATH="$out:$PATH" CC=cc-wrapper LC_ALL=C TZ=UTC SOURCE_DATE_EPOCH=1796083200
export ZIG_LOCAL_CACHE_DIR="$out/zig-local" ZIG_GLOBAL_CACHE_DIR="$out/zig-global"
cd openssl-4.1.1
./Configure "$arch" no-shared no-tests no-apps no-docs no-module no-dso no-comp no-legacy no-zlib --libdir=lib --prefix=/ --openssldir=/etc/ssl
# Keep build paths, uid/gid and the archive-index timestamp out of SDK identity.
archive_flags=()
if [[ -n "${CLYTH_SOURCE_ROOT:-}" ]]; then
    archive_flags=(ARFLAGS=qcD "RANLIB=ranlib -D")
fi
make "${archive_flags[@]}" -j"${JOBS:-4}" build_libs
make "${archive_flags[@]}" "DESTDIR=$out/prefix" install_dev
cd "$out"
sha256sum prefix/lib/libcrypto.a prefix/lib/libssl.a >SHA256SUMS
