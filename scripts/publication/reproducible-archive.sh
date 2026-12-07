#!/usr/bin/env bash
# SPDX-FileCopyrightText: 2026 Muhammad H. Ali
# SPDX-License-Identifier: MIT
# Usage: reproducible-archive.sh DIRECTORY OUTPUT.tar.gz [--without-artifacts]
set -euo pipefail
export LC_ALL=C
[[ $# -eq 2 || ( $# -eq 3 && "$3" == --without-artifacts ) ]] || exit 2
src=$(realpath -- "$1")
out=$(realpath -m -- "$2")
name=$(basename -- "$src")
case "$out" in "$src"/*) echo "Select an output outside the input tree" >&2; exit 2;; esac
exclude=()
if [[ $# -eq 3 ]]; then exclude+=("--exclude=$name/artifacts"); fi
scratch=$(mktemp -- "$out.partial.XXXXXXXX")
trap 'rm -f -- "$scratch"' EXIT
tar --sort=name --mtime=@1795910400 --owner=0 --group=0 --numeric-owner --hard-dereference \
  --format=gnu --mode=u+rwX,go+rX,go-w --exclude=.git --exclude=__pycache__ --exclude=.build \
  "${exclude[@]}" -C "$(dirname -- "$src")" -cf - -- "$name" | gzip -n -1 > "$scratch"
chmod 644 "$scratch"
mv -- "$scratch" "$out"
