#!/usr/bin/env bash
# SPDX-FileCopyrightText: 2022 Muhammad H. Ali (mali5820k)
# SPDX-License-Identifier: MIT
set -euo pipefail
[[ $# == 4 ]] || { echo 'usage: bash source/rebuild.sh CLYTHC CLYTHP BUILD_DIRECTORY TLS_BUILD_CACHE' >&2; exit 2; }
root=$(cd -- "$(dirname -- "$0")" && pwd)
compiler=$(realpath -- "$1")
cli=$(realpath -- "$2")
build=$(realpath -m -- "$3")
cache=$(realpath -m -- "$4")
mkdir -p "$build"
python3 -B "$root/scripts/package-tls-tools.py" --cli "$cli" --compiler "$compiler" \
    --registry "$root/registry" --tls-cache "$cache" --out "$build/service"
for package in 'web@0.1.0' 'serial@0.1.2'; do
    "$cli" --offline --registry "$root/registry" sync "$root/registry/locks/$package.lock" --dest "$build/$package"
done
bash "$build/web@0.1.0/current/web@0.1.0/build-workers.sh" "$compiler" "$build/tools"
bash "$build/serial@0.1.2/current/serial@0.1.2/build-helper.sh" "$compiler" "$build/tools"
# The distribution strips debug and ordinary ELF symbols from these C helpers.
# Keep the installed source package's full notice when rebuilding independently.
for helper in http-workers serial-session; do
    objcopy --strip-all "$build/tools/$helper" "$build/tools/$helper.stripped"
    mv "$build/tools/$helper.stripped" "$build/tools/$helper"
done
python3 - "$root/../manifest.json" "$build" <<'PY'
import hashlib
import json
from pathlib import Path
import sys
manifest = json.loads(Path(sys.argv[1]).read_bytes())
build = Path(sys.argv[2])
for name in ("http-workers", "serial-session", "https-service", "tls-signer"):
    directory = build / ("tools" if name in ("http-workers", "serial-session") else "service/prefix/lib/clyth/tlsserver")
    if hashlib.sha256((directory / name).read_bytes()).hexdigest() != manifest["installedFiles"]["bin/" + name]:
        raise SystemExit("source build differs from qualified executable: " + name)
print("All four native helper binaries reproduce their qualified SHA-256 identities.")
PY
