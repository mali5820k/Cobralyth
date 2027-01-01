#!/usr/bin/env bash
# SPDX-FileCopyrightText: 2026 Muhammad H. Ali
# SPDX-License-Identifier: MIT
# Optional standalone rebuild. build-aarch64.py includes this provider already.
set -euo pipefail
here=$(realpath "$(dirname "$0")")
cc="$(dirname "$(dirname "$(realpath -e "${CLYTHC:?Set CLYTHC to the host compiler}")")")/libexec/zig-c.sh"
exec bash "$here/openssl/build.sh" "$here/openssl/openssl-4.1.1.tar.gz" "${1:?ARM build directory}" "$cc" aarch64-linux-musl
