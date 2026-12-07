#!/usr/bin/env bash
# SPDX-FileCopyrightText: 2022 Muhammad H. Ali (mali5820k)
# SPDX-License-Identifier: MIT
# The caller explicitly selects an instrumented executable. Traces contain data only.
set -Eeuo pipefail
[[ $# == 6 ]] || { echo "usage: $0 CDB RECORDER ORIGINAL INPUT-STEP NEW-VALUE DEST" >&2; exit 2; }
cli=$(realpath -e -- "$1")
app=$(realpath -e -- "$2")
original=$(realpath -e -- "$3")
dest=$(realpath -m -- "$6")
[[ ! -e "$dest" && ! -L "$dest" ]] || { echo "Branch destination already exists." >&2; exit 2; }
work=$(mktemp -d -- "$(dirname -- "$dest")/.cdb-branch.XXXXXXXX")
trap 'rm -rf -- "$work"' EXIT
"$app" "$work/recording" "$5" "$original" "$4"
"$cli" verify-branch "$original" "$4" "$5" "$work/recording"
# Hard-link publication fails if another process created DEST during the replay.
ln -- "$work/recording" "$dest"
