#!/usr/bin/env bash
# SPDX-FileCopyrightText: 2022 Muhammad H. Ali (mali5820k)
# SPDX-License-Identifier: MIT
set -euo pipefail
root="$(cd "$(dirname "$0")/.." && pwd)"
wrapper="$root/scripts/zig-c.sh"
[[ "${0##*/}" != zig-release-cxx.sh ]] || wrapper="$root/scripts/zig-c++.sh"
flags=(-g0)
link=1
for argument in "$@"; do
  case "$argument" in
    -c|-S|-E|-M|-MM) link=0 ;;
  esac
done
if [[ "$link" == 1 ]]; then flags+=(-Wl,--strip-debug); fi
exec "$wrapper" "$@" "${flags[@]}"
