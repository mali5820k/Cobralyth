#!/usr/bin/env bash
# SPDX-FileCopyrightText: 2026 Muhammad H. Ali
# SPDX-License-Identifier: MIT
set -euo pipefail
cd "$(dirname "$0")/.."
mkdir -p .build
work=$(mktemp -d "$PWD/.build/test.XXXXXXXX")
trap 'rm -rf -- "$work"' EXIT
export TMPDIR="$work"
python3 -B scripts/render-licenses.py --check
clythc build-module . --no-packages --name clyth-protobuf -o "$work/wire.cmod"
options=(--no-packages --module "clyth-protobuf=$work/wire.cmod")
for mode in share-by-default copy-by-default; do
    echo "Caller $mode"
    for src in examples/event.clyth tests/check.clyth tests/roundtrip.clyth; do
        name=$(basename "$src" .clyth)
        { echo "module-semantics: $mode"; cat "$src"; } >"$work/$mode-$name.clyth"
        clythc build "$work/$mode-$name.clyth" "${options[@]}" -o "$work/$name"
    done
    "$work/event" > "$work/actual"
    printf '150 ready\n' | cmp - "$work/actual"
    clyth-memcheck "$work/$mode-check.clyth" "${options[@]}"
    python3 -B tests/compare.py "$work/roundtrip"
done
