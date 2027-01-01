# Linux display companion

`clyth-gui` supplies the Clyth renderer. The companion connects it to the Linux display server and GPU through Xlib, libwayland-client, libwayland-egl, libxkbcommon, EGL and GLES. GPU rendering uses a separately installed musl-compatible driver. The x86-64 SDK also includes a software renderer that presents the same mesh directly through Wayland shared-memory buffers. It needs neither XWayland nor EGL. Mesa radeonsi and llvmpipe were exercised. The former used a physical AMD GPU. An installed proprietary or hybrid graphics stack needs its own qualification.

On x86-64 Alpine Linux, supply the matching Mesa EGL/GLES drivers, X11 and Wayland client libraries, libxkbcommon and xkeyboard-config. Rebuilding also needs their development headers, wayland-protocols, wayland-scanner, the Clyth SDK and the SDK-pinned mimalloc checkout. The companion uses the SDK Zig musl backend. Its explicit mimalloc allocations do not interpose on memory owned by the system driver.

## Bundled Wayland

Run `CLYTH_GUI_BACKEND=sdk-wayland CLYTH_GPU_TRACE=1 cdb-desktop --demo` in a Wayland session. Look for `presentation=Wayland wl_shm (software)`. With no external runtime configured the SDK selects this path automatically on Wayland. Keep the SDK directory intact. The companion uses its own musl loader, libwayland-client, libwayland-cursor, libxkbcommon and libffi. The compositor supplies the keyboard map. The system supplies the cursor theme. `wayland-runtime.json` records the exact distributed libraries.

The software renderer reuses up to three frame buffers. A buffer becomes writable again only after the compositor releases it. Busy frames are coalesced. The optional EGL path remains available for accelerated rendering.

## Private musl installation

A second option, used in qualification on Fedora-family Linux, downloads a pinned set of 47 Alpine v3.22 x86-64 archives into a local cache and installs their required files in a new directory. Python 3.12 or newer and an HTTPS trust store are required. The lock contains SHA-256 pins for each archive. Optionally supply `--apk /path/to/apk.static --keys /path/to/trusted/alpine-keys` to additionally verify the original Alpine signatures. In the release qualification all 47 passed both checks.

```sh
python3 -B platform/prepare-sysroot.py --cache .build/apk-cache --directory .build/musl-display
export CLYTH_MUSL_ROOT="$PWD/.build/musl-display"
```

Use `--offline` to rebuild from the populated cache. The destination must be new. Keep the matching Mesa drivers and libraries together. Access to the user's display and GPU device nodes is required. GPU binaries and Alpine packages are supplied by their distributors.

## Platform source

| File | Role |
|---|---|
| process.c | Launches and reaps the application and renderer, connects their counted streams and reports exit statuses |
| x11.c | X11 window, scale, resize, pointer and keyboard events |
| wayland.c | Native XDG toplevel, logical geometry, scale, seat and keymap events |
| device.c | EGL context, shaders, texture/VBO upload, drawing, optional framebuffer capture |
| display.h | Private binary interface inside this companion |

The build generates the XDG shell interface and descriptors with `wayland-scanner`. SHA-256 `9d9e27038ca722f159a361293f8c6cd270dab907ab52de5b8ecfbb8d6b9651c2` identifies the protocol XML. Its pinned upstream source and license are in [the platform provenance](UPSTREAM_PROVENANCE.md). See [external licenses](ExternalLicenses.md) and [the signed-package inventory](sysroot.json) for the build and runtime inputs.

## Installed CDB

The SDK-local cdb-desktop launcher uses paths relative to its installation. In automatic mode it finds a musl EGL runtime from CLYTH_MUSL_ROOT, the SDK's private runtime directory, the user's XDG data directory at clyth/display-musl, or an installed x86-64 musl system. When a Wayland display is available it selects native Wayland. It selects the SDK's own X11/GLX libraries on an X11 or XWayland display when no full EGL runtime is configured. That offline renderer reported Mesa softpipe. Requesting Wayland explicitly on a machine without the musl display libraries produces a diagnostic. A self-contained hardware driver for every Linux graphics stack is outside the current distribution.

```sh
cdb-desktop --check
cdb-desktop ordinary.cdbt --source invoice.clyth
CLYTH_GUI_BACKEND=sdk-x11 cdb-desktop --capture-once invoice.ppm ordinary.cdbt --source invoice.clyth
```

## Rebuild the companion

From the clyth-gui repository, set `prefix` to the installed SDK root and `compiler` to the Cobralyth source checkout. Prepare the musl sysroot above, then run

```sh
python3 -B build-presenter.py --musl-root "$CLYTH_MUSL_ROOT" \
  --mimalloc-source "$compiler/third-party/mimalloc" \
  --sdk-desktop-libs "$prefix/lib/clyth/cdb-desktop/lib" --out .build/desktop
python3 -B tests/renderer.py "$PWD/.build/desktop/graphics"
```

The renderer test runs without a window. The X11 and Wayland interaction tests require a display.
