#!/usr/bin/env bash
# SPDX-FileCopyrightText: 2022 Muhammad H. Ali (mali5820k)
# SPDX-License-Identifier: MIT
set -euo pipefail
sdk=$(dirname -- "$(dirname -- "$(realpath -- "${BASH_SOURCE[0]}")")")
private=$(dirname -- "$(dirname -- "$sdk")")
compiler="$private/releases/${sdk##*/}/bin/clythc"
if (( $# < 2 )); then exec "$compiler" "$@"; fi
case "${1:-}" in
    build|build-module|check|emit-llvm) ;;
    *) exec "$compiler" "$@" ;;
esac
# Keep standalone compilation independent of the package manager.
if [[ -f clyth.lock || -L .clythp/current || -d .clythp/current ]]; then
    packages=1
else
    packages=0
fi
for arg in "${@:3}"; do
    case "$arg" in
        --package-dir|--package-lock|--no-packages) packages=1 ;;
    esac
done
if [[ "$packages" == 0 && "${2:-}" != @* ]]; then exec "$compiler" "$@"; fi
exec python3 -I -B "$private/locked-build.py" "$compiler" "$private/clythp/bin/clythp" "$@"
