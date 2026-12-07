#!/usr/bin/env bash
# SPDX-FileCopyrightText: 2022 Muhammad H. Ali (mali5820k)
# SPDX-License-Identifier: MIT
set -Eeuo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PKG_BIN="${CLYTH_PKG_BIN:-$ROOT/dist/bootstrap/clyth-pkg}"
[[ -x "$PKG_BIN" ]] || "$ROOT/scripts/build-bootstrap.sh"

# Foundational identities are bundled into clythc, never published as packages.
# module-src copies remain frozen bootstrap inputs while the seed is unchanged.
for group in runtime; do
  src="$ROOT/module-src/$group"
  dst="$ROOT/modules/$group"
  rm -rf "$dst"; mkdir -p "$dst"
  while IFS= read -r -d '' module; do
    case "${module##*/}" in clyth-core|collections|string|hash|json|yyjson_clyth) continue ;; esac
    [[ -f "$module/project.json" ]] || continue
    archive="$($PKG_BIN package "$module")"
    cp "$archive" "$dst/"
  done < <(find "$src" -mindepth 1 -maxdepth 1 -type d -print0 | sort -z)
  "$PKG_BIN" registry build "$dst"
done
printf 'Prepared module registries under %s/modules\n' "$ROOT"
