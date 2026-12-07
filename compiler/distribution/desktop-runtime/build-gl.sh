#!/bin/sh
# SPDX-FileCopyrightText: 2026 Muhammad H. Ali
# SPDX-License-Identifier: MIT
# Run inside the pinned Alpine musl build environment. $1 contains the verified release tar.
set -eu
cd "$1"
echo '27d7202968f5639dda590d3647d72c6857cac74031e273edd651fc8ed7f04bda335bccd8a65a961cec368d45d6fe20d004b5375f095266459074f4bc74f5ed98  mesa-25.1.9.tar.xz' | sha512sum -c -
test -d mesa-25.1.9 || tar xf mesa-25.1.9.tar.xz
export SOURCE_DATE_EPOCH=1795910400
export CFLAGS="-O2 -ffile-prefix-map=$PWD=." CXXFLAGS="-O2 -ffile-prefix-map=$PWD=."
meson setup --buildtype release --prefix /usr -Dplatforms=x11 -Dglx=xlib \
    -Dgallium-drivers=softpipe -Dvulkan-drivers= -Dllvm=disabled -Degl=disabled \
    -Dgbm=disabled -Dgles1=disabled -Dgles2=disabled -Dglx-direct=false \
    -Dvalgrind=disabled -Dlibunwind=disabled mesa-build mesa-25.1.9
ninja -j "${JOBS:-8}" -C mesa-build
