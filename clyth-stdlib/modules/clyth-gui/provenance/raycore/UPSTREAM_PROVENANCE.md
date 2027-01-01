# Implementation provenance

clyth-raycore 0.1.0.

Original Clyth public interfaces, integration, ownership, bounds and error handling are MIT licensed. Specific translated implementation sections are credited below.

## raygui

Translated or adapted implementation.

License `Zlib`. Copyright (c) 2014-2023 Ramon Santamaria (@raysan5)

Upstream revision: `25c8c65a6e5f0f4d4b564a0343861898c6f2778b`.

Git commit `25c8c65a6e5f0f4d4b564a0343861898c6f2778b`.

Pinned upstream source revision from the qualified component registry.

- `sources/raygui/src/raygui.h` — SHA-256 `36491f2067a5ff18e366f950dde2945bbcf9f75c1ab560ff9c8ca3ab6c7d0145`.

[Revision or distribution evidence](https://github.com/raysan5/raygui/tree/25c8c65a6e5f0f4d4b564a0343861898c6f2778b)

- controls.clyth — GuiButton interaction, GetTextBounds, GuiListViewEx scrolling, row hit testing, and GetTextIcon adapted to explicit caller-provided input and style.

Files include `controls.clyth`.

[Upstream source](https://github.com/raysan5/raygui/tree/25c8c65a6e5f0f4d4b564a0343861898c6f2778b)

## raylib

Translated or adapted implementation.

License `Zlib`. Copyright (c) 2013-2024 Ramon Santamaria (@raysan5)

Upstream revision: `c1ab645ca298a2801097931d1079b10ff7eb9df8`.

Git commit `c1ab645ca298a2801097931d1079b10ff7eb9df8`.

Pinned upstream source revision from the qualified component registry.

- `ecosystem/upstream/raylib/src/rcore.c` — SHA-256 `cb8d42cb286e9c5fa1666296b3e82d28d4e39469bd588c9b3643ad3564a98d9e`.
- `ecosystem/upstream/raylib/src/rtextures.c` — SHA-256 `300f788ffb01e39463a4fca05ecc5970ba1f60420bac9f92e9cc9029cc304c81`.

[Revision or distribution evidence](https://github.com/raysan5/raylib/tree/c1ab645ca298a2801097931d1079b10ff7eb9df8)

- geometry.clyth — raymath Clamp and rshapes point/rectangle, point/circle and rectangle intersection, adapted to widened logical pixel arithmetic.
- canvas.clyth — rtextures RGBA packing, integer ColorAlphaBlend, ImageDrawLine and clipped rectangle filling, adapted to a native owned Clyth RGBA canvas.
- text.clyth — rtext GetCodepointNext adapted to counted strings and bounds checks.
- font.clyth — rtext LoadFontDefault bitmap and widths, GetGlyphIndex and DrawTextEx layout, adapted to prepacked rows and a software pixel surface.
- tests/glyph-data.py — LoadFontDefault default glyph atlas rectangle placement and integer gathering for regeneration of the data port.

Files include `canvas.clyth`, `font.clyth`, `geometry.clyth`, `tests/glyph-data.py`, `text.clyth`.

[Upstream source](https://github.com/raysan5/raylib/tree/c1ab645ca298a2801097931d1079b10ff7eb9df8)

## Package dependencies

This source package declares no Clyth package dependencies.

## Compiler and runtime

The compiler adds its own linked standard-library and runtime notices to compiled outputs. A source package imports these separately from the SDK.

See [the license index](ExternalLicenses.md) for copyright holders, exact license texts and source references.
