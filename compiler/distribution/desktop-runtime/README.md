# SDK-private CDB desktop runtime

The x86-64 Linux SDK ships a private musl loader, SDL2, X11 client libraries and Mesa 25.1.9 software OpenGL. This closure serves the CDB graphical presenter. The compiler, ordinary Clyth applications and the command-line debugger retain their existing link configurations. An accessible host X11 or XWayland display is required. The software renderer runs without a host OpenGL implementation.

## Release artifacts

- `clyth-sdk-desktop-1.0.0-4-x86_64-linux-musl.tar.gz` expands directly into the tree consumed by the distribution packager's `--desktop` option. Packing this tree with the SDK installs a relocatable `bin/cdb-desktop` and its private resources.
- `clyth-sdk-desktop-1.0.0-4-corresponding-source.tar.gz` contains verified source releases for the thirteen native library origins, the pinned Alpine package recipes and their local inputs for the distributed Alpine-built DSOs. Mesa is compiled from its unmodified upstream release using `build-gl.sh`. Its Alpine recipe is retained as provenance. The included `graphics.notices.zip` supplies the presenter's actual C translation sources, fonts, upstream notices and compiler recipe. Publish this source supplement alongside the SDK binaries.
- Each archive has a detached SHA-256 file. The desktop archive expands to 83 files. Its packaging tree digest is `b71d9311c8bf116cd4096584ed2f243478cb63fdf8296cd769abc7669850f9b7`. The digest includes relative names and file contents in the order used by `scripts/package-release.py`.
- `inputs.json` identifies the source version and SHA-512 for each origin, the pinned package recipe and the SHA-256 of each shipped ELF. Full upstream notices and relevant source headers accompany the libraries in the binary tree. GCC's runtime libraries retain the GCC Runtime Library Exception.

## Reproduce the runtime from a fresh checkout

Use x86-64 Linux, user namespaces, bubblewrap, GNU tar, curl, Bash, Python 3.11 or later, and the compiler release's pinned Zig 0.16.0. Allow about 2 GiB of scratch space. The initial Alpine environment setup needs network access to the pinned v3.22 releases and signed APK repositories. Version drift or missing packages fails the build. The Mesa and presenter builds run locally. `JOBS` controls Mesa's parallelism.

From the repository root, supply the release source supplement and the pinned Zig binary. The procedure recreates the signed build environment and obtains all per-process runtime libraries without an installed CDB, previous desktop tree, or previously built renderer.

```sh
kit=.build/cdb-desktop-source
mkdir -p "$kit"
tar -xzf dist/artifacts/optional/clyth-sdk-desktop-1.0.0-4-corresponding-source.tar.gz -C "$kit"
compiler/distribution/desktop-runtime/recreate.sh "$kit" .build/cdb-desktop-clean \
  dist/toolchains/d565c46b03bffe2681d45ee67ed59e626e8e028ed6a1a70ea64ca1ce44d6fa59/zig
```

The assembled runtime is under `.build/cdb-desktop-clean/desktop-final`. The corresponding archive and SHA-256 files are in its sibling `archives/` directory. The recipe rejects a changed compiler-generated presenter or Mesa DSO before packaging. The byte-pinned third-party DSOs originate from Alpine Linux rather than being rebuilt as part of this SDK recipe. Their corresponding source, including Alpine's GCC and musl patches, is included for inspection, modification and rebuilding using the original packaging recipes.

Release maintainers can refresh the source supplement using the presenter's qualified compilation-source ZIP (also included in the independently versioned graphics source package). This verifies the source archives, all included patches, the presenter source identity and the recipe hashes before sealing. Keep the original notices unchanged.

```sh
python3 -B compiler/distribution/desktop-runtime/source-kit.py \
  --renderer-sources "$kit/graphics.notices.zip" --cache .build/cdb-display-origin \
  --archive .build/clyth-sdk-desktop-1.0.0-4-corresponding-source.tar.gz
```
