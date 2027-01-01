#!/bin/sh
# SPDX-FileCopyrightText: 2026 Muhammad H. Ali
# SPDX-License-Identifier: MIT
set -eu
if [ "$#" -lt 2 ]; then
    echo 'usage: run-presenter.sh BUILD_DIR [--backend wayland|x11|sdk-x11|sdk-wayland] [DISPLAY_OPTIONS] -- CLIENT [ARGS...]' >&2
    exit 2
fi
build=$(CDPATH= cd -- "$1" && pwd)
shift
mode=${CLYTH_GUI_BACKEND:-auto}
option=
for arg do
    if [ -n "$option" ]; then
        if [ "$option" = --backend ]; then mode=$arg; fi
        option=
    elif [ "$arg" = -- ]; then break
    else option=$arg
    fi
done
case "$mode" in auto|x11|wayland|sdk-x11|sdk-wayland) ;; *) echo "Unknown display backend: $mode" >&2; exit 2 ;; esac
runtime=${CLYTH_MUSL_ROOT:-}
if [ -z "$runtime" ]; then
    if [ -x "$build/runtime/lib/ld-musl-x86_64.so.1" ]; then runtime="$build/runtime"
    elif [ -n "${HOME:-}" ] && [ -x "${XDG_DATA_HOME:-$HOME/.local/share}/clyth/display-musl/lib/ld-musl-x86_64.so.1" ]; then runtime="${XDG_DATA_HOME:-$HOME/.local/share}/clyth/display-musl"
    elif [ -x /lib/ld-musl-x86_64.so.1 ]; then runtime=/; fi
fi
if [ -n "$runtime" ] && [ "$mode" != sdk-x11 ] && [ "$mode" != sdk-wayland ]; then
    loader="$runtime/lib/ld-musl-x86_64.so.1"
    libs="$runtime/usr/lib:$runtime/lib"
    if [ -x "$loader" ] && "$loader" --library-path "$libs" --list "$build/display" >/dev/null 2>&1; then
        if [ "$mode" = auto ]; then
            if [ -n "${WAYLAND_DISPLAY:-}" ]; then mode=wayland; else mode=x11; fi
        fi
        if [ "$mode" = wayland ] && [ -z "${WAYLAND_DISPLAY:-}" ]; then echo 'Set WAYLAND_DISPLAY to the native Wayland display.' >&2; exit 1; fi
        if [ "$mode" = x11 ] && [ -z "${DISPLAY:-}" ]; then echo 'Set DISPLAY to the X11 display.' >&2; exit 1; fi
        : "${LIBGL_DRIVERS_PATH:=$runtime/usr/lib/dri}"
        : "${XKB_CONFIG_ROOT:=$runtime/usr/share/X11/xkb}"
        export LIBGL_DRIVERS_PATH XKB_CONFIG_ROOT
        exec "$loader" --library-path "$libs" "$build/display" --core "$build/graphics" --atlas "$build/inter-atlas.gray" --backend "$mode" "$@"
    elif [ -n "${CLYTH_MUSL_ROOT:-}" ]; then
        echo "Display libraries in CLYTH_MUSL_ROOT could not load: $runtime" >&2; exit 1
    fi
fi
libs=${CLYTH_SDK_DESKTOP_LIBS:-}
if [ -z "$libs" ]; then
    if [ -d "$build/../cdb-desktop/lib" ]; then libs="$build/../cdb-desktop/lib"
    elif [ -n "${CLYTH_SDK_ROOT:-}" ]; then libs="$CLYTH_SDK_ROOT/lib/clyth/cdb-desktop/lib"
    elif desktop=$(command -v cdb-desktop 2>/dev/null); then
        bin=$(dirname "$(readlink -f -- "$desktop")")
        libs="$bin/../lib/clyth/cdb-desktop/lib"
    fi
fi
if [ "$mode" = wayland ] || [ "$mode" = sdk-wayland ] || { [ "$mode" = auto ] && [ -n "${WAYLAND_DISPLAY:-}" ]; }; then
    if [ -x "$build/display-shm" ] && [ -n "$libs" ] && [ -x "$libs/ld-musl-x86_64.so.1" ]; then
        test -n "${WAYLAND_DISPLAY:-}" || { echo 'Set WAYLAND_DISPLAY to the native Wayland display.' >&2; exit 1; }
        exec "$libs/ld-musl-x86_64.so.1" --library-path "$build/wayland" "$build/display-shm" --core "$build/graphics" --atlas "$build/inter-atlas.gray" --backend wayland "$@"
    fi
    if [ "$mode" != auto ]; then echo 'Native Wayland needs the SDK display bridge or a musl EGL runtime.' >&2; exit 1; fi
fi
if [ ! -x "$build/display-glx" ] || [ -z "$libs" ] || [ ! -x "$libs/ld-musl-x86_64.so.1" ]; then
    echo 'Supply CLYTH_MUSL_ROOT for EGL, or install the Clyth SDK and its X11/GLX companion.' >&2
    exit 1
fi
if [ -z "${DISPLAY:-}" ]; then
    echo 'The offline SDK renderer needs an X11 or XWayland DISPLAY. For native Wayland configure the musl display runtime.' >&2; exit 1
fi
exec "$libs/ld-musl-x86_64.so.1" --library-path "$libs" "$build/display-glx" --core "$build/graphics" --atlas "$build/inter-atlas.gray" --backend x11 "$@"
