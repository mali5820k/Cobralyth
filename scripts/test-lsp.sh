#!/usr/bin/env sh
# SPDX-FileCopyrightText: 2022 Muhammad H. Ali (mali5820k)
# SPDX-License-Identifier: MIT
set -eu
ROOT=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)
cd "$ROOT/lsp/server"
go test ./...
go vet ./...
printf 'clyth-lsp tests passed\n'
