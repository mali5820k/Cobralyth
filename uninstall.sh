#!/usr/bin/env bash
# SPDX-FileCopyrightText: 2022 Muhammad H. Ali (mali5820k)
# SPDX-License-Identifier: MIT
set -Eeuo pipefail
prefix="$(realpath -m -- "${PREFIX:-$HOME/.local}")"
entry="$prefix/bin/clythc"
[[ -L "$entry" ]] || { echo 'No Clyth release link at the requested prefix.' >&2; exit 1; }
exe="$(realpath -e -- "$entry")"
release="$(dirname -- "$(dirname -- "$exe")")"
[[ "$exe" == "$prefix/lib/clyth/releases/"*/bin/clythc && -f "$release/bootstrap-receipt.json" ]] || exit 1
rm -- "$entry"
rm -r -- "$release"
