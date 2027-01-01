# Implementation provenance

clyth-aesgcm 0.1.0.

Original Clyth public interfaces, integration, ownership, bounds and error handling are MIT licensed. Specific translated implementation sections are credited below.

## bearssl-ct-aes-sbox

Translated or adapted implementation.

License `MIT`. 2016 Thomas Pornin <pornin@bolet.org>

Upstream revision: `0.6`.

Git commit `8ef7680081c61b486622f2d983c0d3d21e83caad`.

Upstream annotated v0.6 resolves to this commit. Source and original license were checked against the official distribution.

- `Official bearssl-0.6.tar.gz` — SHA-256 `6705bba1714961b41a728dfc5debbe348d2966c117649392f8c8139efc83ff14`.
- `src/symcipher/aes_ct.c` — SHA-256 `673c1c82e9a62ba349b806674249b62ed3116482f06f433f6ce71decd9413f0c`.

[Revision or distribution evidence](https://www.bearssl.org/gitweb/?p=BearSSL;a=commit;h=v0.6)

- br_aes_ct_bitslice_Sbox: Boyar–Peralta circuit and bit numbering, translated to four parallel Clyth byte lanes.

Files include `sbox.clyth`.

[Upstream source](https://bearssl.org/bearssl-0.6.tar.gz)

## cifra-gf128

Translated or adapted implementation.

License `CC0-1.0`. 2014 Joseph Birr-Pixton <jpixton@gmail.com>

Upstream revision: `H2O source snapshot 8c95f0682c3ff573c8ab6451ed3587b82eb15a4d`.

Git commit `8c95f0682c3ff573c8ab6451ed3587b82eb15a4d`.

Exact Cifra code from the pinned H2O/picotls distribution. The recorded commit identifies the enclosing H2O tree.

- `h2o-8c95f0682c3ff573c8ab6451ed3587b82eb15a4d/deps/picotls/deps/cifra/src/gf128.c` — SHA-256 `5c118ca34b0e609de431ec902fdbf45e6f73a2041b6e1cf91eb6f85d37cb4adb`.
- `h2o-8c95f0682c3ff573c8ab6451ed3587b82eb15a4d.tar.gz` — SHA-256 `2a30ed60b7d1a32572da188eef11570c7e402383ae2969fd9bec5ccb5aee4c4c`.

[Revision or distribution evidence](https://github.com/h2o/h2o/tree/8c95f0682c3ff573c8ab6451ed3587b82eb15a4d/deps/picotls/deps/cifra)

- cf_gf128_mul and cf_gf128_double_le adapted to two unsigned 64-bit words and masked polynomial reduction.

Files include `ghash.clyth`.

[Upstream source](https://github.com/h2o/h2o/blob/8c95f0682c3ff573c8ab6451ed3587b82eb15a4d/deps/picotls/deps/cifra/src/gf128.c)

## Package dependencies

This source package declares no Clyth package dependencies.

## Compiler and runtime

The compiler adds its own linked standard-library and runtime notices to compiled outputs. A source package imports these separately from the SDK.

See [the license index](ExternalLicenses.md) for copyright holders, exact license texts and source references.
