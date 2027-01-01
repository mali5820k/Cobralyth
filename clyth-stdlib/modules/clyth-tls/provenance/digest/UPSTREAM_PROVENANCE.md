# Implementation provenance

clyth-digest 0.1.0.

Original Clyth public interfaces, integration, ownership, bounds and error handling are MIT licensed. Specific translated implementation sections are credited below.

## monocypher-blake2b

Translated or adapted implementation.

License `BSD-2-Clause`. 2017-2020 Loup Vaillant

Upstream revision: `0d85f98c9d9b0227e42cf795cb527dff372b40a4`.

Git commit `0d85f98c9d9b0227e42cf795cb527dff372b40a4`.

Pinned upstream source revision from the qualified component registry.

- `ecosystem/upstream/monocypher/monocypher.c` — SHA-256 `02174117935699d418443c75a558a287deb06ef8cf7c1adced61d9047d2f323d`.
- `ecosystem/upstream/monocypher/monocypher.h` — SHA-256 `fcaf6ed771358bb4f40fba016f6518ae86ec02b1b877d2cc35ad92d3a26fd7b3`.

[Revision or distribution evidence](https://github.com/LoupVaillant/Monocypher/tree/0d85f98c9d9b0227e42cf795cb527dff372b40a4)

- digest.clyth — Unkeyed BLAKE2b compression, IV and message permutations adapted from src/monocypher.c. Counted input and fixed 32-byte digest output are Clyth adaptations.

Files include `digest.clyth`.

[Upstream source](https://github.com/LoupVaillant/Monocypher/tree/0d85f98c9d9b0227e42cf795cb527dff372b40a4)

## Package dependencies

This source package declares no Clyth package dependencies.

## Compiler and runtime

The compiler adds its own linked standard-library and runtime notices to compiled outputs. A source package imports these separately from the SDK.

See [the license index](ExternalLicenses.md) for copyright holders, exact license texts and source references.
