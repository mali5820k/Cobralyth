#!/usr/bin/env bash
# SPDX-FileCopyrightText: 2022 Muhammad H. Ali (mali5820k)
# SPDX-License-Identifier: MIT
set -euo pipefail
root=$(cd -- "$(dirname -- "$0")" && pwd)
# GNU timeout controls the whole process group, including compiler and server children.
# Leave two seconds for forced cleanup within the twenty-minute wall-clock limit.
case "${1:-run}" in
  prepare|publish|plan|--help|-h) ;;
  *) exec timeout --signal=TERM --kill-after=2s 1197s python3 -B "$root/benchmarks/harness/deadline.py" "$@" ;;
esac
exec python3 -B "$root/benchmarks/harness/campaign.py" "$@"
