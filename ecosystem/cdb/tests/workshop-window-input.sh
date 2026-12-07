#!/bin/sh
# SPDX-FileCopyrightText: 2026 Muhammad H. Ali
# SPDX-License-Identifier: MIT
set -eu
mode=$1; out=$2
win=""
for i in $(seq 1 50); do
    for w in $(xdotool search --name ".*"); do
        if xdotool getwindowgeometry --shell "$w" | grep -Fxq WIDTH=1160; then win=$w; break; fi
    done
    [ -z "$win" ] || break
    sleep .15
done
test -n "$win"
xdotool windowfocus --sync "$win"; sleep .5
xdotool getwindowname "$win" > "$out/window.txt"
xdotool getwindowgeometry "$win" >> "$out/window.txt"
snap() {
    sleep .4
    xwd -silent -nobdrs -id "$win" -out "$out/$1.xwd"
}
click() {
    xdotool mousemove --window "$win" "$1" "$2"
    xdotool mousedown 1; sleep .11; xdotool mouseup 1; sleep .21
}
if [ "$mode" = native ]; then
    click 1057 88; click 811 376; snap 11-native-capture
else
    click 1056 88; snap 01-source
    click 849 88; click 1088 375; snap 02-lifetime
    click 579 676; click 840 375; snap 03-stack
    click 364 676; click 960 375; snap 04-threads
    click 1056 88; click 732 375
    click 129 28; click 163 64; snap 05-replay
    click 724 470; snap 06-replay-verified
    click 129 28; click 171 93; click 470 375
    # A bare X server has no window manager to restore keyboard focus after
    # a recorder subprocess finishes. Focus the precise window being tested.
    xdotool windowfocus --sync "$win"; sleep .3
    test "$(xdotool getwindowfocus)" = "$win"
    xdotool keydown BackSpace; sleep .18; xdotool keyup BackSpace; sleep .24
    xdotool keydown 5; sleep .18; xdotool keyup 5; sleep .24
    snap 07-branch-edit
    click 724 470; snap 08-branch-created
    click 1056 88; click 1110 29; snap 09-light-branch
    xdotool windowsize --sync "$win" 860 640; sleep .6
    snap 10-compact
fi
# Ask the application to exit through its menu.
click 129 28; click 154 178
