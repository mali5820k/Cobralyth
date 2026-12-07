#!/usr/bin/env bash
# SPDX-FileCopyrightText: 2022 Muhammad H. Ali (mali5820k)
# SPDX-License-Identifier: MIT
set -euo pipefail
here=$(cd -- "$(dirname -- "$0")" && pwd)
h2=$(realpath "$1")
out=$(realpath -m "$2")
control=${3:-scheduler}
case "$control" in
    scheduler) upstream=lib/http2/scheduler.c ;;
    timer) upstream=lib/common/timerwheel.c ;;
    *) echo "expected scheduler or timer" >&2; exit 2 ;;
esac
mkdir -p "$out/tmp"
export TMPDIR="$out/tmp"
cc -std=gnu11 -O2 -ffunction-sections -fdata-sections -Wl,--gc-sections -DH2O_USE_LIBUV=0 -D_GNU_SOURCE \
   -I"$h2/include" -I"$h2/deps/picotls/include" -I"$h2/deps/quicly/include" -I"$h2/deps/picohttpparser" \
   -I"$h2/deps/klib" "$here/$control-reference.c" "$h2/$upstream" "$h2/lib/common/memory.c" -o "$out/upstream-$control"
"$out/upstream-$control"
