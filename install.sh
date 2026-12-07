#!/usr/bin/env bash
# SPDX-FileCopyrightText: 2022 Muhammad H. Ali (mali5820k)
# SPDX-License-Identifier: MIT
set -Eeuo pipefail
root="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
public="$root/dist/clythc"
[[ -x "$public" ]] || { echo 'Build the validated release first.' >&2; exit 1; }
release="$(dirname -- "$(dirname -- "$(realpath -- "$public")")")"
[[ -s "$release/bootstrap-receipt.json" && "$release" == "$root/dist/releases/"* ]] || exit 1
prefix="${PREFIX:-$HOME/.local}"; name="${release##*/}"
[[ "$name" == "$(cat "$root/compiler/production-release.txt")" ]] || { echo 'Public SDK differs from the production pin.' >&2; exit 1; }
mkdir -p -- "$prefix/lib/clyth/releases" "$prefix/bin"
destination="$prefix/lib/clyth/releases/$name"
if [[ -L "$destination" ]]; then
  echo 'Refusing to reuse a linked release directory.' >&2; exit 1
elif [[ -d "$destination" ]]; then
  diff -qr -- "$release" "$destination" >/dev/null || { echo 'Installed SDK differs from its qualified source.' >&2; exit 1; }
else
  temp="$(mktemp -d "$prefix/lib/clyth/releases/.install.XXXXXXXX")"
  trap 'rm -rf -- "$temp"' EXIT
  cp -aL -- "$release/." "$temp/"
  mv -T -- "$temp" "$destination"
fi
entry="$prefix/bin/clythc"
if [[ -e "$entry" || -L "$entry" ]]; then
  [[ -L "$entry" && "$(readlink -- "$entry")" == ../lib/clyth/releases/*/bin/clythc ]] || { echo 'Existing bin/clythc belongs to another installation.' >&2; exit 1; }
fi
ln -sfnT -- "../lib/clyth/releases/$name/bin/clythc" "$entry"
