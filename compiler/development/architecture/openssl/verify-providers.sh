#!/usr/bin/env bash
# SPDX-FileCopyrightText: 2026 Muhammad H. Ali
# SPDX-License-Identifier: MIT
# Run one static adapter test per target. No system libssl or network service.
set -euo pipefail
here=$(cd -- "$(dirname -- "$0")" && pwd)
sdk=$(realpath -e "${1:?host SDK prefix}")
out=$(realpath -m "${2:?test output directory}")
cc="$(dirname "$(dirname "$(realpath -e "$sdk/bin/clythc")")")/libexec/zig-c.sh"
export CLYTH_OPENSSL_BUILD=${CLYTH_OPENSSL_BUILD:-"$out/build"}
for cpu in x86_64 aarch64 arm; do
    target=$cpu-linux-musl
    runner=()
    case "$cpu" in
        arm) target=arm-linux-musleabihf; runner=(qemu-arm-static) ;;
        aarch64) runner=(qemu-aarch64-static) ;;
    esac
    lib="$out/$cpu"
    python3 -B "$here/provider.py" "$cc" "$target" "$lib"
    CLYTH_ZIG_TARGET="$target" "$cc" -g0 -O2 \
        -I"$CLYTH_OPENSSL_BUILD/ossl-$cpu/prefix/include" "$here/check-provider.c" \
        "$lib/libclythssl.a" "$lib/libssl.a" "$lib/libcrypto.a" -o "$lib/check"
    file "$lib/check"
    "${runner[@]}" "$lib/check"
done
