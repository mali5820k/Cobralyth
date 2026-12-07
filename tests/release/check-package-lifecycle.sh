#!/usr/bin/env bash
# SPDX-FileCopyrightText: 2022 Muhammad H. Ali (mali5820k)
# SPDX-License-Identifier: MIT
# Run inside a disposable container with the source/tests and artifact directories mounted.
set -euo pipefail
if [[ ${CLYTH_DISPOSABLE_PACKAGE_ROOT:-} != 1 || $# != 4 ]]; then
    echo "usage in disposable root: CLYTH_DISPOSABLE_PACKAGE_ROOT=1 $0 deb|rpm PREVIOUS NEW RECEIPT_DIR" >&2
    exit 2
fi
manager=$1
old=$2
new=$3
out=$4
scripts=$(cd -- "$(dirname -- "$0")" && pwd)
case "$manager" in
    deb) install_pkg() { dpkg -i "$1"/clyth_*.deb; }; remove_pkg() { dpkg -r clyth; } ;;
    rpm) install_pkg() { rpm -Uvh "$1"/clyth-*.rpm; }; remove_pkg() { rpm -e clyth; } ;;
    *) exit 2 ;;
esac
mkdir -p "$out"
install_pkg "$old"
python3 -B "$scripts/check-distribution.py" "$old/manifest.json" --receipt "$out/install.json"
install_pkg "$new"
python3 -B "$scripts/check-distribution.py" "$new/manifest.json" --receipt "$out/upgrade.json"
remove_pkg
for owned in /usr/{lib/clyth,share/clyth,share/doc/clyth,share/licenses/clyth} /usr/bin/{clythc,clyth-lsp,clythp,cdb,cdb-record,cdb-build-debug,cdb-branch,cdb-debug,cdb-gui,cdb-desktop,cdb-session-host,serial-session,http-workers}; do
    [[ ! -e "$owned" && ! -L "$owned" ]]
done
printf '%s\n' "$manager install, upgrade and removal passed" > "$out/removal.txt"
