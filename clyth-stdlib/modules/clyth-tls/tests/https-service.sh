#!/usr/bin/env bash
# SPDX-FileCopyrightText: 2026 Muhammad H. Ali
# SPDX-License-Identifier: MIT
# Only the example uses HTTP. Keep the TLS library dependency-free.
set -eu
root=$(cd "$(dirname "$0")/.." && pwd)
out=$(realpath -m "${1:-$root/.build/https}")
mkdir -p "$out"
cd "$out"
cp "$root/examples/tlsserver/native-https.clyth" main.clyth
clythc build main.clyth -o service
python3 -B "$root/tests/native-service.py" --server "$out/service" --out "$out/results"
