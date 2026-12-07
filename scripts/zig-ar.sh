#!/usr/bin/env bash
# SPDX-FileCopyrightText: 2022 Muhammad H. Ali (mali5820k)
# SPDX-License-Identifier: MIT
set -Eeuo pipefail
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
CLYTH_ZIG="$("$SCRIPT_DIR/resolve-zig.sh")"
export CLYTH_ZIG
exec "$CLYTH_ZIG" ar "$@"
