#!/usr/bin/env bash
# SPDX-FileCopyrightText: 2022 Muhammad H. Ali (mali5820k)
# SPDX-License-Identifier: MIT
set -euo pipefail
root=$(cd "$(dirname "$0")/../.." && pwd)
src=$root/experimental/sorting
out=$root/.build/sort-study
mkdir -p "$out/tmp"
export TMPDIR="$out/tmp"
sed '/^int32 main()/,$d' "$src/radix.clyth" > "$out/ports.clyth"
cat "$src/rust-sort.clyth" "$src/glide.clyth" "$src/adaptive.clyth" "$src/ports-main.clyth" >> "$out/ports.clyth"

compiler=${SORT_CLYTHC:-$root/dist/releases/clyth-v1.0.0-57ee75718de667ac792f4d2b010745b15d1a0909f36c6c7dc4cac5faa93a433e/bin/clythc}
"$compiler" build "$out/ports.clyth" --emit-llvm "$out/ports.ll" -o "$out/ports"
python3 -B "$src/notices.py" clyth "$out/ports"
