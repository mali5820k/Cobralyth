# Inputs for a clean v1.1.0 SDK build

[bootstrap-sdk.py](../bootstrap-sdk.py) checks the SHA-256 of each archive before extraction. The published v1.0.0 host source pin and tool archive are independent inputs. The build checks the frozen sources, builds the v1.0.0 compiler locally, then uses the portable archive for companion tools and the installation layout. It never downloads a v1.1.0 compiler.

| Archive | Contents and provenance |
|---|---|
| `desktop-linux-x86_64.tar.xz` | Linux presenter executables, desktop launcher, font data, Wayland runtime libraries, platform notices and manifest from the qualified x86-64 desktop distribution. The SDK rebuilds the Clyth GUI and graphics components. The platform binaries retain their upstream licenses and attribution. See `lib/clyth/cdb-native/` in the SDK for details. |

The [standard library](../../../../clyth-stdlib/README.md) builds from source in the same checkout. No library archive, secondary checkout or package download is required. The only download on a fresh build is the pinned v1.0.0 portable tool archive. Supply it in `.build/sdk/downloads/` for offline builds.
