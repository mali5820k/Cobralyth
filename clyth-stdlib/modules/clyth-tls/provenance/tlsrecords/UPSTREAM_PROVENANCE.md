# Implementation provenance

tlsrecords@0.3.0.

The Clyth TLS preview supplied the AES and ChaCha suite dispatch and epoch handling. The crypto implementation lineage is recorded for each primitive.

## bearssl-ct-aes-sbox

Source dependency via aesgcm@0.1.0.

License `MIT`. 2016 Thomas Pornin <pornin@bolet.org>

Upstream revision: `0.6`.

Git commit `8ef7680081c61b486622f2d983c0d3d21e83caad`.

Upstream annotated v0.6 resolves to this commit. Source and original license were checked against the official distribution.

- `Official bearssl-0.6.tar.gz` — SHA-256 `6705bba1714961b41a728dfc5debbe348d2966c117649392f8c8139efc83ff14`.
- `src/symcipher/aes_ct.c` — SHA-256 `673c1c82e9a62ba349b806674249b62ed3116482f06f433f6ce71decd9413f0c`.

[Revision or distribution evidence](https://www.bearssl.org/gitweb/?p=BearSSL;a=commit;h=v0.6)

- br_aes_ct_bitslice_Sbox: Boyar–Peralta circuit and bit numbering, translated to four parallel Clyth byte lanes.

[Upstream source](https://bearssl.org/bearssl-0.6.tar.gz)

## cifra-gf128

Source dependency via aesgcm@0.1.0.

License `CC0-1.0`. 2014 Joseph Birr-Pixton <jpixton@gmail.com>

Upstream revision: `H2O source snapshot 8c95f0682c3ff573c8ab6451ed3587b82eb15a4d`.

Git commit `8c95f0682c3ff573c8ab6451ed3587b82eb15a4d`.

Exact Cifra code from the pinned H2O/picotls distribution. The recorded commit identifies the enclosing H2O tree.

- `h2o-8c95f0682c3ff573c8ab6451ed3587b82eb15a4d/deps/picotls/deps/cifra/src/gf128.c` — SHA-256 `5c118ca34b0e609de431ec902fdbf45e6f73a2041b6e1cf91eb6f85d37cb4adb`.
- `h2o-8c95f0682c3ff573c8ab6451ed3587b82eb15a4d.tar.gz` — SHA-256 `2a30ed60b7d1a32572da188eef11570c7e402383ae2969fd9bec5ccb5aee4c4c`.

[Revision or distribution evidence](https://github.com/h2o/h2o/tree/8c95f0682c3ff573c8ab6451ed3587b82eb15a4d/deps/picotls/deps/cifra)

- cf_gf128_mul and cf_gf128_double_le adapted to two unsigned 64-bit words and masked polynomial reduction.

[Upstream source](https://github.com/h2o/h2o/blob/8c95f0682c3ff573c8ab6451ed3587b82eb15a4d/deps/picotls/deps/cifra/src/gf128.c)

## mbedtls-hkdf

Source dependency via tlskeys@0.1.0.

License `Apache-2.0`. The Mbed TLS Contributors

Upstream revision: `068ff080b369adfac81509f9b57b2afabaf82dc5`.

Git commit `068ff080b369adfac81509f9b57b2afabaf82dc5`.

Pinned upstream source revision from the qualified component registry.

- `ecosystem/upstream/mbedtls/library/hkdf.c` — SHA-256 `c23ddf951e5037cf279a8974a6b228711ecdc0e7ada33b0eb3937f540079391c`.

[Revision or distribution evidence](https://github.com/Mbed-TLS/mbedtls/blob/068ff080b369adfac81509f9b57b2afabaf82dc5/library/hkdf.c)

- mbedtls_hkdf_extract.
- mbedtls_hkdf_expand block chaining, counter and length limits.

[Upstream source](https://github.com/Mbed-TLS/mbedtls/blob/068ff080b369adfac81509f9b57b2afabaf82dc5/library/hkdf.c)

## mbedtls-sha256

Source dependency via sha256@0.1.0, tlskeys@0.1.0.

License `Apache-2.0`. The Mbed TLS Contributors

Upstream revision: `068ff080b369adfac81509f9b57b2afabaf82dc5`.

Git commit `068ff080b369adfac81509f9b57b2afabaf82dc5`.

Pinned upstream source revision from the qualified component registry.

- `ecosystem/upstream/mbedtls/library/alignment.h` — SHA-256 `e97b8844abfadc4cc2fecce5b040d58cd53f549c42712205a267e00e372efd3d`.
- `ecosystem/upstream/mbedtls/library/common.h` — SHA-256 `adfd493f8ecb11f87f7e75f270a97cbd05d1902345ef32db51d39c076e4f8fde`.

[Revision or distribution evidence](https://github.com/Mbed-TLS/mbedtls/tree/068ff080b369adfac81509f9b57b2afabaf82dc5)

- library/sha256.c: mbedtls_sha256_starts and K[].
- library/sha256.c: S0, S1, S2, S3, F0, F1, R, P and portable MBEDTLS_SHA256_SMALLER rounds.
- library/sha256.c: incremental block processing and final length and padding.

[Upstream source](https://github.com/Mbed-TLS/mbedtls/tree/068ff080b369adfac81509f9b57b2afabaf82dc5)

## monocypher-ietf-aead

Native port or adapted implementation.

License `BSD-2-Clause`. 2017-2020 Loup Vaillant

Upstream revision: `0d85f98c9d9b0227e42cf795cb527dff372b40a4`.

Git commit `0d85f98c9d9b0227e42cf795cb527dff372b40a4`.

Pinned upstream source revision from the qualified component registry.

- `ecosystem/upstream/monocypher/monocypher.c` — SHA-256 `02174117935699d418443c75a558a287deb06ef8cf7c1adced61d9047d2f323d`.
- `ecosystem/upstream/monocypher/monocypher.h` — SHA-256 `fcaf6ed771358bb4f40fba016f6518ae86ec02b1b877d2cc35ad92d3a26fd7b3`.

[Revision or distribution evidence](https://github.com/LoupVaillant/Monocypher/tree/0d85f98c9d9b0227e42cf795cb527dff372b40a4)

- QUARTERROUND and chacha20_rounds.
- crypto_chacha20_ietf and crypto_chacha20_djb block construction.
- poly_blocks, crypto_poly1305_init and crypto_poly1305_final.

Files include `cipher.clyth`.

[Upstream source](https://github.com/LoupVaillant/Monocypher/tree/0d85f98c9d9b0227e42cf795cb527dff372b40a4)

## Dependencies

aesgcm@0.1.0, sha256@0.1.0, tlskeys@0.1.0

## Build and testing

The SDK supplies musl, mimalloc and the target runtime. Build and qualification tools are recorded separately from runtime inputs.

See [the license index](ExternalLicenses.md) for copyright holders, exact license texts and source references.
