# Implementation provenance

clyth-linux-display@0.2.0.

Original Clyth-project Linux/GPU integration for X11, native Wayland and GLES. Wayland-scanner produces xdg-shell descriptor C and declarations from the exact upstream XML. Explicit mimalloc entry points own adapter buffers.

## mimalloc

A static, non-interposing SDK-pinned mimalloc object owns the companion’s frame, snapshot and texture-upload buffers.

License `MIT`. Microsoft Corporation, Microsoft Research and Daan Leijen. Original per-file notices retained.

Upstream revision: `v3.7.1 (1c842769cd1ef35f044f659804806505b58f0b48)`.

Git commit `1c842769cd1ef35f044f659804806505b58f0b48`.

Pinned upstream source revision from the qualified component registry.

- `third-party/mimalloc/include/mimalloc/alloc/alloc.h` — SHA-256 `d8b79f1a609190b2a4725d005099e097a7b2943084c21005161fe25b1eb17635`.
- `third-party/mimalloc/include/mimalloc/alloc/free.h` — SHA-256 `702b4f12ecd54c52d7213ee42df83fe0baab3549b4fefa704e5f37b3a636e0e2`.

[Revision or distribution evidence](https://github.com/microsoft/mimalloc/tree/1c842769cd1ef35f044f659804806505b58f0b48)

- A static, non-interposing SDK-pinned mimalloc object owns the companion’s frame, snapshot and texture-upload buffers.

Files include `../build-presenter.py`.

[Upstream source](https://github.com/microsoft/mimalloc/tree/1c842769cd1ef35f044f659804806505b58f0b48)

## musl

The SDK provides musl start files and build-time declarations. The externally installed musl loader and libc supply the platform process at run time.

License `LicenseRef-musl-distribution`. Rich Felker et al.; see COPYRIGHT for the per-file exceptions and additional holders.

Upstream revision: `Zig 0.16.0 SDK, archive SHA256 14e4097478f6d582f5b26c884a2fb035d5fb784b27d7fcd0925efbf13941b7ac`.

SDK-packaged musl with a local bounded strnlen repair. The exact enclosing Zig SDK archive and libc source member pin the input; an independent musl commit was not recorded.

- `compiler-support/zig/x86_64-linux/zig-x86_64-linux-0.16.0.tar.xz` — SHA-256 `14e4097478f6d582f5b26c884a2fb035d5fb784b27d7fcd0925efbf13941b7ac`.
- `zig-x86_64-linux-0.16.0/lib/libc/musl/arch/aarch64/atomic_arch.h` — SHA-256 `68121d17f5d852fff33945d8bd70aef2d7c25f35d6932cd7d4ab4a9270881ca1`.

- The SDK provides musl start files and build-time declarations. The externally installed musl loader and libc supply the platform process at run time.

Files include `../build-presenter.py`.

[Upstream source](https://musl.libc.org/)

## zig

The SDK Zig C driver supplies musl-target code generation and startup/link support.

License `MIT`. Zig contributors

Upstream revision: `Zig 0.16.0 SDK, archive SHA256 14e4097478f6d582f5b26c884a2fb035d5fb784b27d7fcd0925efbf13941b7ac`.

Git commit `24fdd5b7a4c1c8b5deb5b56756b9dbc8e08c86a8`.

Verified upstream Zig release tag. The installation artifact is a separately hashed deterministic local SDK repack.

- `compiler-support/zig/x86_64-linux/zig-x86_64-linux-0.16.0.tar.xz` — SHA-256 `14e4097478f6d582f5b26c884a2fb035d5fb784b27d7fcd0925efbf13941b7ac`.

[Revision or distribution evidence](https://codeberg.org/api/v1/repos/ziglang/zig/git/tags/44d9672fed001115e674fd5ddb32747ef43a7af4)

- The SDK Zig C driver supplies musl-target code generation and startup/link support.

Files include `../build-presenter.py`.

[Upstream source](https://ziglang.org/download/0.16.0/)

## wayland-xdg-shell

Generated wire interface and client declarations.

License `MIT`. Copyright © 2008-2013 Kristian Høgsberg Copyright © 2013      Rafael Antognolli Copyright © 2013      Jasper St. Pierre Copyright © 2010-2013 Intel Corporation Copyright © 2015-2017 Samsung Electronics Co., Ltd Copyright © 2015-2017 Red Hat Inc.

Upstream revision: `1.44`.

Git commit `810f1adaf33521cc55fc510566efba2a1418174f`.

The annotated upstream 1.44 tag peels to this commit. The tagged XML matched the installed XML byte for byte.

- `usr/share/wayland-protocols/stable/xdg-shell/xdg-shell.xml` — SHA-256 `9d9e27038ca722f159a361293f8c6cd270dab907ab52de5b8ecfbb8d6b9651c2`.

- wayland-scanner generates the shell object metadata and the request/event declarations used by wayland.c.

Files include `usr/share/wayland-protocols/stable/xdg-shell/xdg-shell.xml`.

[Upstream source](https://gitlab.freedesktop.org/wayland/wayland-protocols)

## xlib-interface

Linked system X11 interface.

License `X11`. Copyright 1985, 1986, 1987, 1991, 1998  The Open Group

Upstream revision: `1.8.11 (Alpine r0)`.

The exact input is pinned by content digest in the signed Alpine installation used for qualification.

- `usr/include/X11/Xlib.h` — SHA-256 `7430c535c4e2b0a31d002d5f9d8f21c6b9f7232e9aad2e297662b90c2591f64d`.

- Display and GPU declarations used to compile the companion. External libraries provide the implementation.

Files include `usr/include/X11/Xlib.h`.

[Upstream source](https://gitlab.freedesktop.org/xorg/lib/libx11)

## wayland-client-interface

Linked system Wayland client interface.

License `MIT`. Copyright © 2008 Kristian Høgsberg

Upstream revision: `1.23.1 (Alpine r3)`.

The exact input is pinned by content digest in the signed Alpine installation used for qualification.

- `usr/include/wayland-client-core.h` — SHA-256 `1b171e398220ff4b555f7cac456394bef730cd3964e560a56dd8b3fc4087c530`.

- Display and GPU declarations used to compile the companion. External libraries provide the implementation.

Files include `usr/include/wayland-client-core.h`.

[Upstream source](https://gitlab.freedesktop.org/wayland/wayland)

## khronos-platform

Khronos graphics platform declarations.

License `MIT`. Copyright (c) 2008-2018 The Khronos Group Inc.

Upstream revision: `Alpine mesa-dev 25.1.9-r0`.

The exact input is pinned by content digest in the signed Alpine installation used for qualification.

- `usr/include/KHR/khrplatform.h` — SHA-256 `7b1e01aaa7ad8f6fc34b5c7bdf79ebf5189bb09e2c4d2e79fc5d350623d11e83`.

- Display and GPU declarations used to compile the companion. External libraries provide the implementation.

Files include `usr/include/KHR/khrplatform.h`.

[Upstream source](https://github.com/KhronosGroup/EGL-Registry)

## libffi-runtime

Dynamically linked by the bundled Wayland software presenter. The SDK redistributes the unmodified Alpine x86-64 libraries.

License `MIT`. Anthony Green, Red Hat, Inc and contributors

Upstream revision: `v3.8.3`.

The package hashes and Alpine packaging commits are in sysroot.json. The payload hashes identify the exact libraries shipped.

- `libffi-3.8.3-r0.apk` — SHA-256 `07432867f650c9b5b39120175f1713be372d5cd3887cf0e3f007d61068068b63`.
- `libffi.so.8` — SHA-256 `f3ff849bfce693bfebc5f4aa618a9860e31c14fb6f95a01d5b686773a25d8632`.

[Revision or distribution evidence](wayland-runtime.json)

Files include `wayland-runtime.json`.

[Upstream source](https://github.com/libffi/libffi/blob/v3.8.3/LICENSE)

## wayland-runtime

Dynamically linked by the bundled Wayland software presenter. The SDK redistributes the unmodified Alpine x86-64 libraries.

License `MIT`. Kristian Høgsberg, Intel Corporation, Benjamin Franzke and contributors

Upstream revision: `1.23.1`.

The package hashes and Alpine packaging commits are in sysroot.json. The payload hashes identify the exact libraries shipped.

- `wayland-libs-client-1.23.1-r3.apk` — SHA-256 `1772469c9f58e9ae06c03905a42844fb87cc060c16555c6182c4015fd19c46fa`.
- `libwayland-client.so.0` — SHA-256 `28356db26ad30f42436c4cd9d716bff35a4bca0c068f3229606bb4668a8cf591`.
- `wayland-libs-cursor-1.23.1-r3.apk` — SHA-256 `8f579a499aee8b42ee7fbc1ad906b10e6fd8fa7828b1fbff0d8fd5e8c863f9c8`.
- `libwayland-cursor.so.0` — SHA-256 `5eb99441c63ca90b62063352844a16e8718041d3c325c13f92567c009c459b00`.

[Revision or distribution evidence](wayland-runtime.json)

Files include `wayland-runtime.json`.

[Upstream source](https://github.com/wayland-mirror/wayland/blob/1.23.1/COPYING)

## xkbcommon-runtime

Dynamically linked by the bundled Wayland software presenter. The SDK redistributes the unmodified Alpine x86-64 libraries.

License `MIT AND MIT-open-group AND HPND AND HPND-sell-variant AND LicenseRef-digital-equipment-corporation`. The libxkbcommon authors and contributors listed in the original notices

Upstream revision: `xkbcommon-1.8.1`.

The package hashes and Alpine packaging commits are in sysroot.json. The payload hashes identify the exact libraries shipped.

- `libxkbcommon-1.8.1-r2.apk` — SHA-256 `8b7424f706e47e9e1123acb625323816191499334fcfc2ecae2d1a03805866b7`.
- `libxkbcommon.so.0` — SHA-256 `0a641c2d6b4ef97c26e2391dec52a8a1ccda1fb6f61b8a4a08f74aa68c2bbe74`.

[Revision or distribution evidence](wayland-runtime.json)

Files include `wayland-runtime.json`.

[Upstream source](https://github.com/xkbcommon/libxkbcommon/blob/xkbcommon-1.8.1/LICENSE)

## Operating system and GPU

The binary uses the Linux process and file descriptor ABI, Xlib, libwayland-client, libwayland-egl, libxkbcommon, EGL and GLES. Externally installed distribution packages supply these shared libraries and their transitive dependencies. The versioned Alpine archive pins, package sources and declared licenses are in platform/sysroot.json. No GPU driver, shared system library or keyboard data is bundled.

See [the license index](ExternalLicenses.md) for copyright holders, exact license texts and source references.
