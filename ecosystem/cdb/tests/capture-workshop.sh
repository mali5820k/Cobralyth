#!/usr/bin/env bash
# SPDX-FileCopyrightText: 2026 Muhammad H. Ali
# SPDX-License-Identifier: MIT
# Reproduce actual CDB developer workshop windows. See workshop-capture.md.
set -euo pipefail
if [[ $# != 4 ]]; then
    echo "Usage: $0 SDK-PREFIX RECORDED-SESSION-DIR NATIVE-SESSION-DIR NEW-OUTPUT-DIR" >&2
    exit 2
fi
here=$(cd -- "$(dirname -- "$0")" && pwd)
sdk=$(realpath -- "$1"); recorded=$(realpath -- "$2"); native=$(realpath -- "$3"); out=$(realpath -m -- "$4")
for tool in Xvfb xdotool xwd magick python3 timeout; do command -v "$tool" >/dev/null; done
mkdir -- "$out"
workshop="$sdk/share/clyth/examples/cdb-workshop"
key=$(python3 -c 'import sys,json; print(json.load(open(sys.argv[1]))["source"])' "$native/quote-debug.cdb.json")
export CLYTH_GUI_TRACE=1
"$sdk/bin/cdb-desktop" --check > "$out/component-check.txt"
Xvfb -displayfd 1 -screen 0 1440x960x24 -ac -nolisten tcp > "$out/display-id" 2> "$out/display.log" &
server=$!; app=
cleanup() {
    if [[ -n "$app" ]]; then kill "$app" 2>/dev/null || true; fi
    kill "$server" 2>/dev/null || true; wait "$server" 2>/dev/null || true
}
trap cleanup EXIT
for ((i=0; i<100; i++)); do [[ ! -s "$out/display-id" ]] || break; sleep .05; done
[[ -s "$out/display-id" ]]; export DISPLAY=":$(cat "$out/display-id")"
for mode in semantic native; do
    if [[ $mode == semantic ]]; then
        args=("$recorded/ordinary.cdbt" invoice.clyth 66 --source "$recorded/invoice.clyth"
              --recorder "$recorded/invoice" --output "$out/branch.cdbt")
    else
        args=("$native/quote.cdbt" "$key" 13 --source-map "$key" "$workshop/native.clyth" --native-capture)
    fi
    "$sdk/bin/cdb-desktop" "${args[@]}" > "$out/$mode.log" 2>&1 & app=$!
    "$here/workshop-window-input.sh" "$mode" "$out"
    for ((i=0; i<120; i++)); do ! kill -0 "$app" 2>/dev/null && break; sleep .05; done
    ! kill -0 "$app" 2>/dev/null || { echo "CDB did not close through its Session menu" >&2; exit 1; }
    wait "$app"; app=
done
grep -Fxq 'Invoice total: 30' "$out/semantic.log"
grep -Fxq 'Invoice total: 37' "$out/semantic.log"
"$sdk/bin/cdb" verify-tape "$recorded/ordinary.cdbt" 3 5 "$out/branch.cdbt" > "$out/branch-validation.txt"
"$sdk/bin/cdb" get "$out/branch.cdbt" 13 1 total >> "$out/branch-validation.txt"
grep -q 'total = 37$' "$out/branch-validation.txt"
for image in "$out"/*.xwd; do
    magick "$image" -define png:exclude-chunks=date,time "${image%.xwd}.png"
done
(cd "$out" && sha256sum -- *.png *.xwd branch.cdbt > SHA256SUMS)
