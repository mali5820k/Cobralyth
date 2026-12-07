#!/usr/bin/env bash
# SPDX-FileCopyrightText: 2022 Muhammad H. Ali (mali5820k)
# SPDX-License-Identifier: MIT
set -euo pipefail
root=$(cd "$(dirname "$0")/../.." && pwd)
dir=$root/.build/sort-study
src=$root/experimental/sorting
mkdir -p "$dir/tmp"
export TMPDIR="$dir/tmp"
for pin in "glidesort a9bac7f27179d7d2d97ab6fdebbd42dd6477de3d" "quadsort 4c357224cd9b53382248affc64e295726697bd35"; do
    read -r name revision <<< "$pin"
    if [[ $(git -C "$dir/$name" rev-parse HEAD) != "$revision" ]] || [[ -n $(git -C "$dir/$name" status --porcelain) ]]; then
        echo "Expected pristine $name at $revision" >&2; exit 1
    fi
done
rustc --edition 2021 --crate-type rlib --crate-name glidesort -C opt-level=2 "$dir/glidesort/src/lib.rs" -o "$dir/libglidesort.rlib"
rustc --edition 2021 --crate-type staticlib -C opt-level=2 "$src/rust.rs" --extern glidesort="$dir/libglidesort.rlib" -o "$dir/librustsort.a"
clang -std=c11 -O2 -I"$dir/quadsort/src" -c "$src/quad.c" -o "$dir/quad.o"
g++ -std=c++20 -O2 "$src/native.cpp" "$dir/quad.o" "$dir/librustsort.a" -ldl -lpthread -lm -o "$dir/native"

compiler=${SORT_CLYTHC:-$root/dist/releases/clyth-v1.0.0-57ee75718de667ac792f4d2b010745b15d1a0909f36c6c7dc4cac5faa93a433e/bin/clythc}
"$compiler" build "$src/radix.clyth" --emit-llvm "$dir/radix.ll" -o "$dir/radix"
python3 -B "$src/notices.py" native "$dir/native"
