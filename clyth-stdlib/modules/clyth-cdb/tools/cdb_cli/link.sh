#!/usr/bin/env bash
# SPDX-FileCopyrightText: 2026 Muhammad H. Ali
# SPDX-License-Identifier: MIT
# Link the native CLI with the launch adapter using the same SDK as the frontend.
set -euo pipefail
sdk=$(dirname "$(dirname "$(realpath "$1")")")
ir=$2
out=$3
shift 3
work=$(mktemp -d "$(dirname "$ir")/link.XXXXXXXX")
objcopy --redefine-sym main=clyth_start "$sdk/lib/platform.o" "$work/start.o"
objects=()
for file in "$@"; do
    obj=$work/${#objects[@]}.o
    ar p "$file" unit.o > "$obj"
    objects+=("$obj")
done
"$sdk/libexec/zig-c.sh" -g0 -s -Wno-override-module -Wl,--gc-sections "$ir" "$work/start.o" "$sdk/lib/standard.o" "$(dirname "$0")/linux.c" "${objects[@]}" "$sdk/lib/allocator.o" -o "$work/cdb"
"$sdk/libexec/audit_no_gnu_abi.sh" "$work/cdb"
mv "$work/cdb" "$out"
rm -f "$work/start.o" "${objects[@]}"
rmdir "$work"
