#!/usr/bin/env bash
# SPDX-FileCopyrightText: 2022 Muhammad H. Ali (mali5820k)
# SPDX-License-Identifier: MIT
set -Eeuo pipefail
root=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/../.." && pwd)
out=$(realpath -m -- "${1:-$root/.build/clythp}")
cli=$(realpath -- "${CLYTHC:-$root/dist/clythc}"); sdk=$(dirname "$(dirname "$cli")")
case "${2:-}" in ''|--local-only) ;; *) echo 'usage: build.sh [OUT [--local-only]]' >&2;exit 2;; esac
mkdir -p "$out/bin" "$out/libexec" "$out/.build"
# Each run prepares an independent payload before replacing an existing tool.
temp=$(mktemp -d "$out/.build/build-XXXXXX")
trap 'rm -rf -- "$temp"' EXIT
cd -- "$temp"
"$cli" build-module "$root/packages/incubator/digest" --name digest -o digest.cmod
"$cli" build-module "$root/packages/incubator/sha256" --name sha256 -o sha256.cmod
"$cli" build "$root/ecosystem/clythp/src" --module digest=digest.cmod --module sha256=sha256.cmod -o clythp-core
export ZIG_GLOBAL_CACHE_DIR="$out/.build/zig-global" ZIG_LOCAL_CACHE_DIR="$out/.build/zig-local"
args=(); libs=(); notices=()
if [[ "${2:-}" != --local-only ]]; then
    tlsdir=$(realpath -m -- "${CLYTHP_TLS_BUILD:-$out/.build/tls}")
    "$root/ecosystem/clythp/build-tls-provider.sh" "$tlsdir"
    args=(-DCLYTHP_TLS "-I$tlsdir/prefix/include" "$root/ecosystem/clythp/native/tls.c")
    libs=("$tlsdir/prefix/lib/libssl.a" "$tlsdir/prefix/lib/libcrypto.a" -ldl)
    python3 -B "$root/ecosystem/clythp/native/notices.py" "$temp/notices"
    notices=("$temp/notices/openssl.json")
fi
"$sdk/libexec/zig-c.sh" -std=c11 -Wall -Wextra -Werror -g0 -s "$root/ecosystem/clythp/native/session.c" "${args[@]}" "${libs[@]}" "$sdk/lib/allocator.o" -pthread -o clythp
"$sdk/libexec/audit_no_gnu_abi.sh" clythp
"$sdk/libexec/audit_no_gnu_abi.sh" clythp-core
python3 -B "$sdk/libexec/notices.py" "$sdk/ExternalLicenses.json" clythp.licenses.json "${notices[@]}"
for f in clythp-core clythp-core.licenses.json;do install -m"$(stat -c%a "$f")" "$f" "$out/libexec/$f";done
for f in clythp clythp.licenses.json;do install -m"$(stat -c%a "$f")" "$f" "$out/bin/$f";done
if [[ -d notices ]];then
    mkdir -p "$out/share/licenses/clythp";install -m644 notices/* "$out/share/licenses/clythp/"
fi
cp "$root/LICENSE" "$out/LICENSE"
