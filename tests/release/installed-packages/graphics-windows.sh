#!/usr/bin/env bash
# SPDX-FileCopyrightText: 2026 Muhammad H. Ali
# SPDX-License-Identifier: MIT
# Capture actual renderer interactions on filesystem-local, network-isolated X11.
set -euo pipefail
audit=$(realpath "${1:?supply audit root}")
root=$(dirname "$(realpath "$0")")
out="$audit/evidence/windows"
mkdir -p "$out"
export TMPDIR="$audit/tmp" MAGICK_TEMPORARY_PATH="$audit/tmp"
alpine=(bwrap --die-with-parent --unshare-user --unshare-net --uid 0 --gid 0 --ro-bind "$audit/x11/base" / --bind "$audit/tmp" /tmp --bind "$out" /mnt --proc /proc --dev /dev)
"${alpine[@]}" /usr/bin/Xvfb -displayfd 1 -screen 0 1280x900x24 -ac -nolisten tcp > "$out/display-id" 2>"$out/xserver.log" &
display_pid=$!
app=''
trap '[[ -z "$app" ]] || kill "$app" 2>/dev/null || true; kill "$display_pid" 2>/dev/null || true; wait "$display_pid" 2>/dev/null || true' EXIT
for _ in {1..100}; do [[ ! -s "$out/display-id" ]] || break; sleep .05; done
display=:$(cat "$out/display-id")
platform='/opt/Clyth SDK/lib/clyth/cdb-desktop'
for example in gui graphics; do
    presenter="$platform/libexec/graphics"
    if [[ $example == graphics ]]; then presenter=/projects/graphics/presenter/libexec/graphics; fi
    "$root/isolate.sh" "$audit" /usr/bin/env DISPLAY="$display" SDL_VIDEODRIVER=x11 SDL_VIDEO_GL_DRIVER="$platform/lib/libGL.so.1" \
      CLYTH_GUI_TRACE=1 CLYTH_GUI_FONTS="$platform/share/fonts" CLYTH_GUI_WINDOW_TITLE="Installed $example" \
      "$platform/lib/ld-musl-x86_64.so.1" --library-path "$platform/lib" "$presenter" -- "/projects/$example/application" \
      >"$out/$example.log" 2>&1 & app=$!
    timeout 20 "${alpine[@]}" --setenv DISPLAY "$display" /bin/sh -ec '
        app=$1
        id=$(xdotool search --sync --name "^Installed ${app}$" | head -1)
        sleep 1
        xwd -silent -id "$id" -out "/mnt/$app-before.xwd"
        click() { xdotool mousemove --window "$id" "$1" "$2" mousedown 1; sleep .12; xdotool mouseup 1; sleep .4; }
        if [ "$app" = gui ]; then
            xdotool windowsize "$id" 860 580; sleep .3
            click 785 50
            click 200 95
            xdotool type Test
            sleep .3
            xwd -silent -id "$id" -out "/mnt/$app-after.xwd"
            click 110 222
        else
            click 80 67
            xwd -silent -id "$id" -out "/mnt/$app-after.xwd"
            xdotool windowfocus "$id" key Escape
        fi' sh "$example"
    for _ in {1..80}; do kill -0 "$app" 2>/dev/null || break; sleep .05; done
    if kill -0 "$app" 2>/dev/null; then echo "Renderer did not close $example" >&2; exit 1; fi
    wait "$app"; app=''
    for f in "$out/$example"-*.xwd; do magick "$f" -define png:exclude-chunks=date,time "${f%.xwd}.png"; done
    if cmp -s "$out/$example-before.png" "$out/$example-after.png"; then echo "Interaction produced identical image" >&2; exit 1; fi
done
