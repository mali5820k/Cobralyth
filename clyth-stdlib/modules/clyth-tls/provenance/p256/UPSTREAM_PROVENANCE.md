# Implementation provenance

clyth-p256 0.1.0.

Original Clyth public interfaces, integration, ownership, bounds and error handling are MIT licensed. Specific translated implementation sections are credited below.

## bearssl-i31-p256-ecdh

Translated or adapted implementation.

License `MIT`. 2016 Thomas Pornin <pornin@bolet.org>

Upstream revision: `0.6`.

Git commit `8ef7680081c61b486622f2d983c0d3d21e83caad`.

Upstream annotated v0.6 resolves to this commit. Source and original license were checked against the official distribution.

- `Official bearssl-0.6.tar.gz` — SHA-256 `6705bba1714961b41a728dfc5debbe348d2966c117649392f8c8139efc83ff14`.
- `src/int/i31_montmul.c` — SHA-256 `c2a8a366679fc13ce77e207f11f627d3f1e6cae2b57610215774eb5c5058064e`.
- `src/ec/ec_prime_i31.c` — SHA-256 `2fbdc4b6c97efee814e22e35e881b84ebc7b43f91f06d08425072b69f1f38032`.

[Revision or distribution evidence](https://www.bearssl.org/gitweb/?p=BearSSL;a=commit;h=v0.6)

- src/int/i31_montmul.c br_i31_montymul adapted to a nine-limb field in field.clyth.
- src/ec/ec_prime_i31.c code_double, code_add and point_mul adapted in jacobian.clyth and ecdh.clyth; Montgomery representation and point validation specialized for P-256.
- Original Clyth work includes SecretBytes storage, field register allocation, key generation, TLS encodings and the test harness.

Files include `constants.clyth`, `ecdh.clyth`, `field.clyth`, `jacobian.clyth`.

[Upstream source](https://bearssl.org/bearssl-0.6.tar.gz)

## Package dependencies

This source package declares no Clyth package dependencies.

## Compiler and runtime

The compiler adds its own linked standard-library and runtime notices to compiled outputs. A source package imports these separately from the SDK.

See [the license index](ExternalLicenses.md) for copyright holders, exact license texts and source references.
