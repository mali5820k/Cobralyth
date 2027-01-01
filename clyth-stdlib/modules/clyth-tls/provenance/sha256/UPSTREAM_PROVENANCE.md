# Implementation provenance

clyth-sha256 0.1.0.

Original Clyth public interfaces, integration, ownership, bounds and error handling are MIT licensed. Specific translated implementation sections are credited below.

## mbedtls-sha256

Translated or adapted implementation.

License `Apache-2.0`. The Mbed TLS Contributors

Upstream revision: `068ff080b369adfac81509f9b57b2afabaf82dc5`.

Git commit `068ff080b369adfac81509f9b57b2afabaf82dc5`.

Pinned upstream source revision from the qualified component registry.

- `ecosystem/upstream/mbedtls/library/alignment.h` — SHA-256 `e97b8844abfadc4cc2fecce5b040d58cd53f549c42712205a267e00e372efd3d`.
- `ecosystem/upstream/mbedtls/library/common.h` — SHA-256 `adfd493f8ecb11f87f7e75f270a97cbd05d1902345ef32db51d39c076e4f8fde`.

[Revision or distribution evidence](https://github.com/Mbed-TLS/mbedtls/tree/068ff080b369adfac81509f9b57b2afabaf82dc5)

- sha256.clyth — Initial state, round constants, portable SHA-256 message expansion and compression, incremental buffering and final big-endian padding adapted from library/sha256.c. Checked slice updates, context lifecycle and hexadecimal output are original Clyth.

Files include `sha256.clyth`.

[Upstream source](https://github.com/Mbed-TLS/mbedtls/tree/068ff080b369adfac81509f9b57b2afabaf82dc5)

## Package dependencies

This source package declares no Clyth package dependencies.

## Compiler and runtime

The compiler adds its own linked standard-library and runtime notices to compiled outputs. A source package imports these separately from the SDK.

See [the license index](ExternalLicenses.md) for copyright holders, exact license texts and source references.
