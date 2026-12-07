#!/usr/bin/env bash
# SPDX-FileCopyrightText: 2022 Muhammad H. Ali (mali5820k)
# SPDX-License-Identifier: MIT
set -Eeuo pipefail
here=$(cd -- "$(dirname -- "$0")" && pwd)
root=$(cd -- "$here/../.." && pwd)
out=$(realpath -m -- "${1:-$root/.build/cdb}")
mkdir -p -- "$out"
compiler=$(realpath -e -- "${CLYTHC:-$root/dist/clythc}")
cd -- "$out"
"$compiler" build-module "$here" --name cdb -o cdb.cmod
"$compiler" build "$here/cli" --module cdb=cdb.cmod -o cdb
"$compiler" build "$here/examples/ledger.clyth" --module cdb=cdb.cmod -o ledger
"$compiler" build-module "$root/packages/incubator/gui" --name gui -o gui.cmod
"$compiler" build "$here/gui" --module cdb=cdb.cmod --module gui=gui.cmod -o cdb-gui
"$compiler" build "$here/examples/live.clyth" --module cdb=cdb.cmod -o live
"$compiler" build "$here/examples/workers.clyth" --module cdb=cdb.cmod -o workers
"$compiler" build "$here/examples/tape.clyth" --module cdb=cdb.cmod -o tape
sdk=$(dirname "$(dirname "$compiler")")
export ZIG_GLOBAL_CACHE_DIR="${ZIG_GLOBAL_CACHE_DIR:-$out/.build/zig-global}" ZIG_LOCAL_CACHE_DIR="${ZIG_LOCAL_CACHE_DIR:-$out/.build/zig-local}"
"$sdk/libexec/zig-c.sh" -std=c11 -Wall -Wextra -Werror -O2 -g0 -s "$here/os/session.c" \
    "$sdk/lib/allocator.o" -pthread -o cdb-session-host
"$sdk/libexec/audit_no_gnu_abi.sh" cdb-session-host
python3 -B "$sdk/libexec/notices.py" "$sdk/ExternalLicenses.json" cdb-session-host.licenses.json "$here/gui/sources.txt.licenses.json"
