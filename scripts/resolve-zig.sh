#!/usr/bin/env bash
# SPDX-FileCopyrightText: 2022 Muhammad H. Ali (mali5820k)
# SPDX-License-Identifier: MIT
set -Eeuo pipefail

# Resolve the pinned Zig compiler shipped with Clyth. The normal path never
# consults PATH, so a Clyth build does not depend on a system Zig install.
PINNED_ZIG_VERSION="0.16.0"
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
SOURCE_ROOT="$(cd "$SCRIPT_DIR/.." && pwd)"

host_arch="$(uname -m)"
case "$host_arch" in
  x86_64|amd64)
    host_key="x86_64-linux"
    archive_name="zig-x86_64-linux-${PINNED_ZIG_VERSION}.tar.xz"
    extracted_name="zig-x86_64-linux-${PINNED_ZIG_VERSION}"
    ;;
  aarch64|arm64)
    host_key="aarch64-linux"
    archive_name="zig-aarch64-linux-${PINNED_ZIG_VERSION}.tar.xz"
    extracted_name="zig-aarch64-linux-${PINNED_ZIG_VERSION}"
    ;;
  *)
    printf 'error: Clyth has no bundled Zig support payload for host architecture %s\n' "$host_arch" >&2
    exit 2
    ;;
esac

# Zig 0.16.0's bundled strnlen vector-scans a max-sized slice, which can read
# past a valid NUL into an inaccessible page. Repair that dependency itself.
# Keep the supplied SDK immutable: prepare one complete private SDK copy, with
# an explicit source patch, rather than overriding C functions at link/runtime.
# C/C++ wrappers and installed distributions all use this same resolver.
prepare_zig() {
  local candidate sdk source contents original repaired cache_key cache_root prepared temporary
  candidate="$(readlink -f "$1")"
  sdk="$(dirname "$candidate")"
  source="$sdk/lib/c/string.zig"
  [[ -f "$source" ]] || { printf 'error: complete pinned Zig SDK is required: %s\n' "$source" >&2; exit 2; }
  original='fn strnlen(str: [*:0]const c_char, max: usize) callconv(.c) usize {
    return std.mem.findScalar(u8, @ptrCast(str[0..max]), 0) orelse max;
}'
  repaired='fn strnlen(str: [*:0]const c_char, max: usize) callconv(.c) usize {
    // Clyth pinned SDK repair: do not read beyond the first NUL or max.
    var length: usize = 0;
    while (length < max and str[length] != 0) : (length += 1) {}
    return length;
}'
  contents="$(cat "$source")"
  if [[ "$contents" == *"$repaired"* ]]; then printf '%s\n' "$candidate"; return; fi
  [[ "$contents" == *"$original"* ]] || {
    printf 'error: unrecognized Zig 0.16.0 strnlen source; refusing an unverified repair: %s\n' "$source" >&2
    exit 2
  }
  # The base path and exact affected source identify this reproducible SDK copy.
  cache_key="$(printf '%s\n%s' "$candidate" "$contents" | sha256sum)"
  cache_key="${cache_key%% *}"
  cache_root="${CLYTH_TOOLCHAIN_CACHE:-$SOURCE_ROOT/.build/compiler-support}"
  prepared="$cache_root/zig-repaired/$host_key/$cache_key"
  if [[ ! -x "$prepared/zig" ]]; then
    mkdir -p "$(dirname "$prepared")"
    temporary="$prepared.prepare-$$"
    mkdir "$temporary"
    cp -a --reflink=auto "$sdk/." "$temporary/"
    printf '%s\n' "${contents/"$original"/"$repaired"}" > "$temporary/lib/c/string.zig"
    printf 'Zig %s; Clyth strnlen repair 1; base %s\n' "$PINNED_ZIG_VERSION" "$candidate" > "$temporary/CLYTH_TOOLCHAIN_REPAIRS.txt"
    # Publish only a complete copy. Concurrent resolvers may publish the same
    # content first; neither process changes the original SDK or partial copy.
    if ! mv -T "$temporary" "$prepared" 2>/dev/null; then
      rm -rf "$temporary"
      [[ -x "$prepared/zig" ]] || { printf 'error: cannot publish repaired Zig SDK\n' >&2; exit 2; }
    fi
  fi
  printf '%s\n' "$prepared/zig"
}

verify_zig() {
  local candidate="$1"
  [[ -x "$candidate" ]] || return 1
  local version
  version="$("$candidate" version 2>/dev/null || true)"
  [[ "$version" == "$PINNED_ZIG_VERSION" ]] || {
    printf 'error: Clyth requires Zig %s, but %s reports %s\n' "$PINNED_ZIG_VERSION" "$candidate" "${version:-unknown}" >&2
    exit 2
  }
  prepare_zig "$candidate"
}

# An explicit override is allowed for development/packaging, but it must still
# be the exact pinned version. It is never required for normal Clyth use.
if [[ -n "${CLYTH_ZIG:-}" ]]; then
  verify_zig "$CLYTH_ZIG" || {
    printf 'error: CLYTH_ZIG is not executable: %s\n' "$CLYTH_ZIG" >&2
    exit 2
  }
  exit 0
fi

# Installed compiler support layout: compiler-support/bin/resolve-zig.sh plus
# compiler-support/zig/<host>/...
installed_support_root="$(cd "$SCRIPT_DIR/.." && pwd)"
source_support_root="$SOURCE_ROOT/compiler-support"
for support_root in "$installed_support_root" "$source_support_root"; do
  extracted="$support_root/zig/$host_key/$extracted_name/zig"
  if [[ -x "$extracted" ]]; then
    verify_zig "$extracted"
    exit 0
  fi

done

# Source archives carry the compressed host payload. Extract it once into the
# generated .build tree, preserving the source archive as immutable input.
archive="$source_support_root/zig/$host_key/$archive_name"
if [[ ! -f "$archive" ]]; then
  printf 'error: bundled Zig %s payload is missing for host %s: %s\n' "$PINNED_ZIG_VERSION" "$host_key" "$archive" >&2
  if [[ "$host_key" == "aarch64-linux" ]]; then
    printf '       install/use an AArch64 Clyth distribution that includes the matching host Zig payload.\n' >&2
  fi
  exit 2
fi

build_root="${CLYTH_TOOLCHAIN_CACHE:-$SOURCE_ROOT/.build/compiler-support}/zig/$host_key"
zig_path="$build_root/$extracted_name/zig"
if [[ ! -x "$zig_path" ]]; then
  mkdir -p "$build_root"
  tmp="$build_root/.extract-${extracted_name}-$$"
  rm -rf "$tmp"
  mkdir -p "$tmp"
  (cd "$(dirname "$archive")" && sha256sum --check --status "$archive_name.sha256") || {
    printf 'error: pinned SDK archive checksum failed: %s\n' "$archive" >&2
    exit 2
  }
  # The installed toolchain belongs to the extracting user. Archive publisher
  # uid/gid values may be unavailable in a container or restricted user namespace.
  tar --no-same-owner -xJf "$archive" -C "$tmp"
  [[ -x "$tmp/$extracted_name/zig" ]] || {
    printf 'error: bundled Zig archive did not contain %s/zig\n' "$extracted_name" >&2
    rm -rf "$tmp"
    exit 2
  }
  if ! mv -T "$tmp/$extracted_name" "$build_root/$extracted_name" 2>/dev/null; then
    [[ -x "$zig_path" ]] || { printf 'error: incomplete concurrent SDK extraction\n' >&2; exit 2; }
  fi
  rm -rf "$tmp"
fi
verify_zig "$zig_path"
