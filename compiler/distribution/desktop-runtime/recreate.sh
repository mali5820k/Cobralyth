#!/bin/sh
# SPDX-FileCopyrightText: 2026 Muhammad H. Ali
# SPDX-License-Identifier: MIT
# Clean runtime reconstruction. The unpacked source supplement is input $1.
set -eu
src=$(realpath "$1")
work=$(realpath -m "$2")
zig=$(realpath "$3")
here=$(dirname "$(readlink -f "$0")")
repo=$(realpath "$here/../../..")
case "$work" in "$repo"/.build/*) ;; *) echo 'Choose a fresh directory inside the checkout .build directory.' >&2; exit 2;; esac
test ! -e "$work" || { echo 'Choose a fresh output directory.' >&2; exit 2; }
mkdir -p "$work/alpine" "$work/mesa" "$work/temp" "$work/zig-cache" "$work/zig-global"
export TMPDIR="$work/temp" ZIG_LOCAL_CACHE_DIR="$work/zig-cache" ZIG_GLOBAL_CACHE_DIR="$work/zig-global" PYTHONDONTWRITEBYTECODE=1
alpine=alpine-minirootfs-3.22.8-x86_64.tar.gz
curl --fail --location --output "$work/$alpine" "https://dl-cdn.alpinelinux.org/alpine/v3.22/releases/x86_64/$alpine"
(cd "$work" && echo "2d7f46af9b7e86ad64ebeba3fe9b75b62dd5b259e708afb2ab21268f627696e5  $alpine" | sha256sum -c -)
tar --no-same-owner -xf "$work/$alpine" -C "$work/alpine"
cp /etc/resolv.conf "$work/alpine/etc/resolv.conf"
# Only apk uses the network. Every version, including transitive dependencies, is constrained.
bwrap --die-with-parent --unshare-user --uid 0 --gid 0 --bind "$work/alpine" / \
    --ro-bind "$here/build-packages.lock" /packages.lock --bind "$work/temp" /tmp --proc /proc --dev /dev \
    /bin/sh -ec 'xargs /sbin/apk add --no-cache < /packages.lock'
cp "$src/origin/mesa/mesa-25.1.9.tar.xz" "$here/build-gl.sh" "$work/mesa"
bwrap --die-with-parent --unshare-user --unshare-net --uid 0 --gid 0 --ro-bind "$work/alpine" / \
    --bind "$work/mesa" /mnt --bind "$work/temp" /tmp --proc /proc --dev /dev /bin/sh /mnt/build-gl.sh /mnt
python3 "$here/prepare.py" --sysroot "$work/alpine" --sources "$src" \
    --mesa "$work/mesa/mesa-build/src/gallium/targets/libgl-xlib/libGL.so.1.5.0" --out "$work/runtime"
gui="$repo/packages/incubator/gui/distribution"
python3 "$gui/rebuild.py" --notices "$src/graphics.notices.zip" --musl-sdl-so "$work/runtime/lib/libSDL2-2.0.so.0" --out "$work/presenter" --zig "$zig"
python3 "$gui/package.py" --qualified "$work/presenter" --out "$work/archives"
python3 "$here/assemble.py" --runtime "$work/runtime" \
    --renderer "$work/archives/clyth-cdb-renderer-1.0.0-4-x86_64-linux-musl.tar.gz" \
    --out "$work/desktop-final" --archive "$work/archives/clyth-sdk-desktop-1.0.0-4-x86_64-linux-musl.tar.gz"
