#!/usr/bin/env bash
# SPDX-FileCopyrightText: 2026 Muhammad H. Ali
# SPDX-License-Identifier: MIT
set -eu
here=$(cd "$(dirname "$0")" && pwd)
tool=${1:-cli}
dir=$here/.build/$tool
case "$tool" in
  cli) dep=clyth-cli ;;
  gui) dep=clyth-gui ;;
  fingerprint) dep=clyth-tls ;;
  *) echo "Usage: bash build-tool.sh [cli|gui|fingerprint]" >&2; exit 2 ;;
esac
mkdir -p "$dir"
clythc build-module "$here" --name clyth-cdb --no-packages -o "$dir/clyth-cdb.cmod"
flags=(--module "clyth-cdb=$dir/clyth-cdb.cmod")
clythc build-module "$here/../$dep" --no-packages --name "$dep" -o "$dir/$dep.cmod"
flags+=(--module "$dep=$dir/$dep.cmod")
if [[ "$tool" == cli ]]; then flags+=(--emit-llvm "$dir/cdb.ll"); fi
clythc build "$here/tools/cdb_$tool" --no-packages "${flags[@]}" -o "$dir/cdb-$tool"
if [[ "$tool" == cli ]]; then
  bash "$here/tools/cdb_cli/link.sh" "$(command -v clythc)" "$dir/cdb.ll" "$dir/cdb-cli" "$dir/clyth-cdb.cmod" "$dir/clyth-cli.cmod"
fi
