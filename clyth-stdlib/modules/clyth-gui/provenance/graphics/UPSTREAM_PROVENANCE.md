# Implementation provenance

graphics@0.2.0.

Original Clyth engineering consumes the previously published Clyth GUI frame contract. The native renderer implements the published roles, color semantics, source-cell grid, timeline and icon commands. The component layout and event policy belong to gui@0.3.0. Font outlines and metrics are upstream material.

## gui-inter-fonts

Pinned Inter Regular and SemiBold typefaces supply UI text. The generated alpha texture and Clyth glyph metrics use their outlines and advances.

License `OFL-1.1`. Copyright (c) 2016 The Inter Project Authors

Upstream revision: `v4.1`.

Git commit `e3a3d4c57d5ecc01453a575621882a384c1995a3`.

Upstream release tag resolved to this commit. The separately hashed TTF files are the actual distributed font builds.

- `assets/Inter-Regular.ttf` — SHA-256 `40d692fce188e4471e2b3cba937be967878f631ad3ebbbdcd587687c7ebe0c82`.
- `assets/Inter-SemiBold.ttf` — SHA-256 `78a843fade9d4612a5567302fb595b56976eb5fcebf4fea5a5912d638bafcde3`.

[Revision or distribution evidence](https://api.github.com/repos/rsms/inter/commits/v4.1)

- Pinned Inter Regular and SemiBold typefaces supply UI text. The generated alpha texture and Clyth glyph metrics use their outlines and advances.

Files include `assets/Inter-Regular.ttf`, `assets/Inter-SemiBold.ttf`, `assets/inter-atlas.gray`, `font.clyth`.

[Upstream source](https://github.com/rsms/inter/tree/v4.1)

## gui-liberation-mono

Pinned Liberation Mono supplies code and numeric text in the texture and Clyth metrics.

License `OFL-1.1`. Digitized data copyright (c) 2010 Google Corporation, reserved font names Arimo, Tinos and Cousine Copyright (c) 2012 Red Hat, Inc., reserved font name Liberation

Upstream revision: `2.1.5`.

Git commit `4b0192046158094654e865245832c66d2104219e`.

Upstream release tag resolved to this commit. The separately hashed TTF files are the actual distributed font builds.

- `assets/LiberationMono-Regular.ttf` — SHA-256 `f2b83c763e8afd21709333370bed4774337fae82267937e2b5aea7e2fbd922c1`.

[Revision or distribution evidence](https://api.github.com/repos/liberationfonts/liberation-fonts/commits/2.1.5)

- Pinned Liberation Mono supplies code and numeric text in the texture and Clyth metrics.

Files include `assets/LiberationMono-Regular.ttf`, `assets/inter-atlas.gray`, `font.clyth`.

[Upstream source](https://github.com/liberationfonts/liberation-fonts/tree/2.1.5)

## gui@0.3.0

Clyth source dependency. The renderer imports GUI input and frame primitives. The native component demo also imports the GUI layout and controls.

License `MIT`. Muhammad H. Ali (mali5820k)

Upstream revision: `v0.3.0`.

The separately staged GUI release ZIP is pinned by the package lock.

- `gui-0.3.0.zip` — SHA-256 `b37663e42c9b83c966754cc7164a0d8fdebd29c8dbb77a5449171fe4b385ef16`.

[Revision or distribution evidence](https://github.com/mali5820k/clyth-gui/releases/tag/v0.3.0)

- These sources are independently versioned in the Clyth GUI repository and are covered by its MIT license.

Files include `main.clyth`, `scene.clyth`.

## Reference presenter

The separately distributed raylib/raygui/SDL renderer from graphics@0.1.0 exercised the same application for differential testing. Its C sources and binaries are absent from the Clyth package.

## Linux display companion

The optional platform companion contains original operating-system and GPU integration code, pinned protocol descriptions compiled from upstream XML, and a statically linked mimalloc object. Its separate source and binary archives carry their own provenance inventory. The SDK supplies the Clyth compiler, musl and mimalloc used by the Clyth renderer.

## Prior Clyth renderer sources

The source bundle from graphics@0.1.0 has SHA-256 709723bb13bb384d1623a1fd0a18e9d5dfd042a363ce566625dce1d48c75a771. The original MIT frame adapter sources/adapter/graphics.c is copyright 2022 Muhammad H. Ali, SHA-256 a639bd07156f33bac23d8a4ff8862c1b810aece23383cb326fa6de58c382c54d. Native Clyth preserves its control identifiers, counted frames and input meanings. The source grid, control roles, palette, focus and selected-row behavior follow the original MIT sources/adapter/studio.h, copyright 2026 Muhammad H. Ali, SHA-256 fe86a7908058edfc1b20cdff31a6d1c70eba82c93b23238f45029c5bb7dcadbe. This native renderer supplies its own Clyth geometry, scene ownership, glyph packing and event processing. The byte-pinned prior bundle is in the independent clyth-graphics repository at release tag v0.1.0.

See [the license index](ExternalLicenses.md) for copyright holders, exact license texts and source references.
