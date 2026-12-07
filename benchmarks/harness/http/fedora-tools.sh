#!/usr/bin/env bash
# SPDX-FileCopyrightText: 2022 Muhammad H. Ali (mali5820k)
# SPDX-License-Identifier: MIT
# Optional project-local build tools for the Fedora 44 benchmark host.
set -euo pipefail
root=$(cd "$(dirname "$0")/../../.." && pwd)
deps="$root/.build/http-portfolio/deps"
mkdir -p "$deps"; cd "$deps"
fetch() {
    local output=$1 sha=$2 url=$3
    if [[ ! -f "$output" ]]; then curl --fail --location --retry 2 "$url" -o "$output"; fi
    printf '%s  %s\n' "$sha" "$output" | sha256sum -c -
}
fetch cargo.rpm f40dee71dbe948e249fb88404f8533adf4bb855c9f36acd5a8499ab9011dbf13 https://kojipkgs.fedoraproject.org/packages/rust/1.99.1/2.fc44/x86_64/cargo-1.99.1-2.fc44.x86_64.rpm
fetch boost.rpm d0c97924013930ffc1721a96b0f6fe2c7261b45718720dd36f40bbf57369cbf0 https://kojipkgs.fedoraproject.org/packages/boost/1.90.0/7.fc44/x86_64/boost-devel-1.90.0-7.fc44.x86_64.rpm
rpm2cpio cargo.rpm | cpio --quiet -idm './usr/bin/cargo'
rpm2cpio boost.rpm | cpio --quiet -idm './usr/include/boost/*'
