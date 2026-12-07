#!/usr/bin/env bash
# SPDX-FileCopyrightText: 2022 Muhammad H. Ali (mali5820k)
# SPDX-License-Identifier: MIT
set -Eeuo pipefail
prefix="$(cd "$(dirname "$(realpath "${BASH_SOURCE[0]}")")/.." && pwd)"
"$prefix/bin/compiler-driver" "$@"
[[ ! -f "$prefix/libexec/notices.py" ]] || exit 0
case "${1:-}" in build|build-module)
    shift 2
    while (( $# >= 2 )); do
        if [[ "$1" == -o ]]; then cp -- "$prefix/ExternalLicenses.json" "$2.licenses.json"; break; fi
        shift 2
    done
esac
