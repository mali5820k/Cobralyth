#!/usr/bin/env bash
# SPDX-FileCopyrightText: 2026 Muhammad H. Ali
# SPDX-License-Identifier: MIT
set -euo pipefail
root=$(cd "$(dirname "$0")/../../.." && pwd)
compiler=$(realpath "${CLYTHC:-$root/dist/clythc}")
sdk=$(dirname "$(dirname "$compiler")")
out=${VECTOR_DIAG_DIR:-$root/.build/vector-cold-diagnostic}
mkdir -p "$out"
cd "$out"
export TMPDIR="$PWD/tmp" CLYTH_TOOLCHAIN_CACHE="$PWD/toolchain-cache"
export ZIG_LOCAL_CACHE_DIR="$PWD/zig-local" ZIG_GLOBAL_CACHE_DIR="$PWD/zig-global"
mkdir -p "$TMPDIR"
cc="$sdk/libexec/zig-c.sh"
"$compiler" emit-llvm "$root/benchmarks/clyth/collections.clyth" -o app.ll
"$cc" -g0 -Wno-override-module -c app.ll -o app.o
"$cc" -g0 -c "$root/tests/release/vector-cold/observer.c" -o observer.o
libs=("$sdk/lib/platform.o" "$sdk/lib/standard.o" "$sdk/lib/allocator.o")
"$cc" -g0 -s -Wl,--gc-sections app.o "${libs[@]}" -o control
objcopy --redefine-sym clyth_nativeMonotonicNanos=observe_timer \
        --redefine-sym malloc=observe_malloc --redefine-sym calloc=observe_calloc \
        --redefine-sym realloc=observe_realloc app.o diagnostic.o
"$cc" -g0 -s -Wl,--gc-sections diagnostic.o observer.o "${libs[@]}" -o observed
sha256sum "$compiler" app.ll "${libs[@]}" > binaries.sha256
getconf PAGESIZE > base-page-bytes.txt
cat /sys/kernel/mm/transparent_hugepage/enabled > thp-policy.txt
cat /sys/kernel/mm/transparent_hugepage/hpage_pmd_size > huge-page-bytes.txt
printf '2 16384 173 36\n' > case.input
for exe in control observed; do
    taskset -c "${VECTOR_CPU:-0}" "./$exe" > "$exe.rows" 2> "$exe.trace"
    awk 'NF != 3 || $1 <= 0 || $2 != 16384 || $3 != 16384 {bad=1} END {exit bad || NR != 36}' "$exe.rows"
done
printf 'Cold Vector raw intervals and allocation trace: %s\n' "$PWD"
