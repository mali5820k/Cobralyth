#!/bin/sh
# SPDX-FileCopyrightText: 2022 Muhammad H. Ali (mali5820k)
# SPDX-License-Identifier: MIT
# Requires the musl renderer, Xvfb, Mesa, xdotool and a compiled CDB client.
set -eu
if test "$#" != 4 && test "$#" != 6; then
    echo "usage: $0 RENDERER CDB-GUI TRACE NEW-OUTPUT-DIRECTORY [BREAKPOINT-SOURCE LINE]" >&2
    exit 2
fi
graphics=$(realpath "$1"); app=$(realpath "$2"); trace=$(realpath "$3")
mkdir "$4"; cd "$4"
mkdir xdg; chmod 700 xdg
export XDG_RUNTIME_DIR="$PWD/xdg" CLYTH_GUI_TRACE=1 LIBGL_ALWAYS_SOFTWARE=1 SDL_VIDEODRIVER=x11
Xvfb -displayfd 1 -screen 0 1440x960x24 -ac -nolisten tcp >display 2>xvfb.log &
server=$!; client=
cleanup() {
    if test -n "$client"; then kill "$client" 2>/dev/null || true; fi
    kill "$server" 2>/dev/null || true; wait "$server" 2>/dev/null || true
}
trap cleanup EXIT
ready() {
    n=0
    while test ! -s "$1"; do
        kill -0 "$2" || { echo "process exited before writing $1" >&2; exit 1; }
        n=$((n+1)); test "$n" -lt 200 || exit 1; sleep .05
    done
    sleep .12
}
ready display "$server"; DISPLAY=:$(cat display); export DISPLAY
"$graphics" --snapshot "$PWD/current.png" -- "$app" "$trace" "${5:-ledger.clyth}" "${6:-27}" >host.out 2>host.err &
client=$!; ready current.png "$client"; mv current.png initial.png
# X servers without locale data can omit the legacy WM_NAME property.
window=
for id in $(xdotool search --name '.*'); do
    if xdotool getwindowgeometry --shell "$id" | grep -qx WIDTH=1160; then window=$id; break; fi
done
test -n "$window"; xdotool windowfocus --sync "$window"
key() { xdotool keydown "$1"; sleep .15; xdotool keyup "$1"; }
click() {
    xdotool mousemove --window "$window" "$1" "$2"
    xdotool mousedown 1; sleep .14; xdotool mouseup 1
}
snap() { ready current.png "$client"; mv current.png "$1.png"; }
key Tab; snap focus-first
if cmp -s initial.png focus-first.png; then echo "Missing keyboard focus ring" >&2; exit 1; fi
key Return; snap keyboard-menu
key Escape; snap keyboard-dismiss
click 1055 88; snap breakpoint
click 1087 375; snap ownership-history
click 960 375; snap threads
click 845 375; snap stack
click 1109 28; snap light-theme
xdotool windowsize --sync "$window" 860 640; snap compact
click 129 28; snap session-menu
click 154 178
i=0; while kill -0 "$client" 2>/dev/null; do i=$((i+1)); test "$i" -lt 80 || exit 1; sleep .05; done
wait "$client"; client=
