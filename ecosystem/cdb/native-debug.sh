#!/usr/bin/env bash
# SPDX-FileCopyrightText: 2022 Muhammad H. Ali (mali5820k)
# SPDX-License-Identifier: MIT
set -Eeuo pipefail
[[ $# -gt 0 ]] || { echo "usage: $0 EXECUTABLE [ARG ...]" >&2; exit 2; }
program=$(realpath -e -- "$1")
shift
if command -v gdb >/dev/null; then tool=gdb; elif command -v gdb.minimal >/dev/null; then tool=gdb.minimal
else echo "Install GDB for native process debugging." >&2; exit 2; fi
exec "$tool" -nx -q -iex 'set auto-load off' -iex 'set debuginfod enabled off' -ex 'set startup-with-shell off' --args "$program" "$@"
