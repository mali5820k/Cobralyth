# Implementation provenance

tlsclient@0.5.1.

The Clyth TLS preview supplied the TLS 1.3 handshake, retry, ticket discard, key update, cipher selection and certificate binding. Numeric TCP dialing and reading current host UTC through the target standard library are original Clyth integration. Initial TLS 1.3 CertificateRequest parsing, empty client Certificate and bounded TCP address fallback are original Clyth implementations of RFC 8446 and RFC 8879. The optional and mandatory peer behaviors were checked with OpenSSL and an upstream Kubernetes API server. Go and OpenSSL served as interoperability references.

## bearssl-ct-aes-sbox

Source dependency via tlsrecords@0.3.0, aesgcm@0.1.0.

License `MIT`. 2016 Thomas Pornin <pornin@bolet.org>

Upstream revision: `0.6`.

Git commit `8ef7680081c61b486622f2d983c0d3d21e83caad`.

Upstream annotated v0.6 resolves to this commit. Source and original license were checked against the official distribution.

- `Official bearssl-0.6.tar.gz` — SHA-256 `6705bba1714961b41a728dfc5debbe348d2966c117649392f8c8139efc83ff14`.
- `src/symcipher/aes_ct.c` — SHA-256 `673c1c82e9a62ba349b806674249b62ed3116482f06f433f6ce71decd9413f0c`.

[Revision or distribution evidence](https://www.bearssl.org/gitweb/?p=BearSSL;a=commit;h=v0.6)

- br_aes_ct_bitslice_Sbox: Boyar–Peralta circuit and bit numbering, translated to four parallel Clyth byte lanes.

[Upstream source](https://bearssl.org/bearssl-0.6.tar.gz)

## bearssl-i31-p256-ecdh

Source dependency via p256@0.1.0.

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

[Upstream source](https://bearssl.org/bearssl-0.6.tar.gz)

## cifra-gf128

Source dependency via tlsrecords@0.3.0, aesgcm@0.1.0.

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

Source dependency via tlsrecords@0.3.0, tlskeys@0.1.0.

License `Apache-2.0`. The Mbed TLS Contributors

Upstream revision: `068ff080b369adfac81509f9b57b2afabaf82dc5`.

Git commit `068ff080b369adfac81509f9b57b2afabaf82dc5`.

Pinned upstream source revision from the qualified component registry.

- `ecosystem/upstream/mbedtls/library/hkdf.c` — SHA-256 `c23ddf951e5037cf279a8974a6b228711ecdc0e7ada33b0eb3937f540079391c`.

[Revision or distribution evidence](https://github.com/Mbed-TLS/mbedtls/blob/068ff080b369adfac81509f9b57b2afabaf82dc5/library/hkdf.c)

- mbedtls_hkdf_extract.
- mbedtls_hkdf_expand block chaining, counter and length limits.

[Upstream source](https://github.com/Mbed-TLS/mbedtls/blob/068ff080b369adfac81509f9b57b2afabaf82dc5/library/hkdf.c)

## mbedtls-pkix-public-sha2-ec

Source dependency via x509@0.4.0.

License `Apache-2.0`. The Mbed TLS Contributors

Upstream revision: `068ff080b369adfac81509f9b57b2afabaf82dc5`.

Git commit `068ff080b369adfac81509f9b57b2afabaf82dc5`.

Pinned upstream source revision from the qualified component registry.

- `experimental/native-tls/x509/upstream/ecdsa.c` — SHA-256 `9c02115727714c0d6fff5cc47ca01c5f375b0e8eda54f935b0c16d23e45b0325`.

[Revision or distribution evidence](https://github.com/Mbed-TLS/mbedtls/tree/068ff080b369adfac81509f9b57b2afabaf82dc5)

- library/sha512.c: SHA-384/SHA-512 initialization, round constants, portable compression, big-endian final blocks.
- library/ecp_curves.c: NIST P-256 and P-384 p, n, b and generator point tables.
- library/ecp.c: a=-3 Jacobian doubling and mixed affine-Jacobian addition including exceptional public cases.
- library/ecdsa.c: mbedtls_ecdsa_verify_restartable public scalar checks, truncation, inverse, linear combination and final coordinate verification.

[Upstream source](https://github.com/Mbed-TLS/mbedtls/tree/068ff080b369adfac81509f9b57b2afabaf82dc5)

## mbedtls-sha256

Source dependency via tlsrecords@0.3.0, tlskeys@0.1.0, sha256@0.1.0, x509@0.4.0.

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

## mbedtls-x509-profile

Source dependency via x509@0.4.0.

License `Apache-2.0`. The Mbed TLS Contributors

Upstream revision: `068ff080b369adfac81509f9b57b2afabaf82dc5`.

Git commit `068ff080b369adfac81509f9b57b2afabaf82dc5`.

Pinned upstream source revision from the qualified component registry.

- `ecosystem/upstream/mbedtls/library/asn1parse.c` — SHA-256 `d7d4ab84977626f3cb741ec6d606591f1665defad6d8c17e1c957022803d3ded`.
- `ecosystem/upstream/mbedtls/library/x509_crt.c` — SHA-256 `3b484debf0811babaa87450f689e38d7ed60257193c67bbe78f2c89d4226b027`.

[Revision or distribution evidence](https://github.com/Mbed-TLS/mbedtls/tree/068ff080b369adfac81509f9b57b2afabaf82dc5)

- library/asn1parse.c: mbedtls_asn1_get_tag and mbedtls_asn1_get_len.
- library/bignum_core.c: mbedtls_mpi_core_montmul_init, mbedtls_mpi_core_montmul, multiplied limb accumulation and final reduction.
- library/rsa.c: rsa_rsassa_pkcs1_v15_encode, RSASSA v1.5 verification, mgf_mask and mbedtls_rsa_rsassa_pss_verify_ext.
- library/x509_crt.c: independent reference for X.509 basic constraints, key usage and subject alternative name handling.

[Upstream source](https://github.com/Mbed-TLS/mbedtls/tree/068ff080b369adfac81509f9b57b2afabaf82dc5)

## monocypher-ietf-aead

Source dependency via tlsrecords@0.3.0.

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

[Upstream source](https://github.com/LoupVaillant/Monocypher/tree/0d85f98c9d9b0227e42cf795cb527dff372b40a4)

## monocypher-x25519

Source dependency via x25519@0.1.0.

License `BSD-2-Clause`. 2017-2020 Loup Vaillant Daniel J. Bernstein (SUPERCOP ref10 X25519 implementation)

Upstream revision: `0d85f98c9d9b0227e42cf795cb527dff372b40a4`.

Git commit `0d85f98c9d9b0227e42cf795cb527dff372b40a4`.

Pinned upstream source revision from the qualified component registry.

- `ecosystem/upstream/monocypher/monocypher.c` — SHA-256 `02174117935699d418443c75a558a287deb06ef8cf7c1adced61d9047d2f323d`.
- `ecosystem/upstream/monocypher/monocypher.h` — SHA-256 `fcaf6ed771358bb4f40fba016f6518ae86ec02b1b877d2cc35ad92d3a26fd7b3`.

[Revision or distribution evidence](https://github.com/LoupVaillant/Monocypher/tree/0d85f98c9d9b0227e42cf795cb527dff372b40a4)

- fe_add, fe_sub, fe_cswap, FE_CARRY, fe_mul, fe_mul_small, fe_frombytes, fe_tobytes, invsqrt power chain, scalarmult, crypto_x25519 and crypto_x25519_public_key.

[Upstream source](https://github.com/LoupVaillant/Monocypher/tree/0d85f98c9d9b0227e42cf795cb527dff372b40a4)

## mbedtls-rsa-private-profile

The rsasecret dependency provides native RSA-PSS client authentication..

License `Apache-2.0`. The Mbed TLS Contributors

Upstream revision: `068ff080b369adfac81509f9b57b2afabaf82dc5`.

Git commit `068ff080b369adfac81509f9b57b2afabaf82dc5`.

Pinned upstream source revision from the qualified component registry.

- `ecosystem/upstream/mbedtls/library/bignum_core.c` — SHA-256 `0881aacce52499184aa33641c24ca6075bf533b31f61c5358923a655490bcfa6`.

[Revision or distribution evidence](https://github.com/Mbed-TLS/mbedtls/tree/068ff080b369adfac81509f9b57b2afabaf82dc5)

- library/bignum_core.c: mbedtls_mpi_core_mla, montmul, exp_mod_precompute_window, exp_mod fixed four-bit window, ct_uint_table_lookup with masked full-table traversal, gcd_modinv_odd; private fixed-width limb workspaces in limbs.clyth.
- library/rsa.c: rsa_gen_rand_with_inverse, rsa_prepare_blinding, rsa_unblind, mbedtls_rsa_private MBEDTLS_RSA_NO_CRT, mgf_mask and rsa_rsassa_pss_sign_no_mode_check in sign.clyth.

Files include `limbs.clyth`, `sign.clyth`.

[Upstream source](https://github.com/Mbed-TLS/mbedtls/tree/068ff080b369adfac81509f9b57b2afabaf82dc5)

## Dependencies

tlsrecords@0.3.0, tlskeys@0.1.0, sha256@0.1.0, aesgcm@0.1.0, x25519@0.1.0, x509@0.4.0, p256@0.1.0

## Build and testing

The SDK supplies musl, mimalloc and the target runtime. Build and qualification tools are recorded separately from runtime inputs.

## IPv4 endpoints

The glue selecting the existing X.509 packed-IP verifier and omitting DNS SNI for numeric HTTPS authorities is original Clyth work. RFC 9525 §6.4, RFC 6066 §3 and RFC 3986 §3.2.2 specify the interoperable behavior. The underlying X.509 path validator is unchanged.

## Client credential changes

The client-role TLS 1.3 transcript, credential selection and Kubernetes integration are original Clyth adaptations and integration work. RSA arithmetic and certificate parsing retain their pinned Mbed TLS implementation provenance. RFC 8446 §§4.2.3–4.4.4 specifies the protocol.

## Single client intermediate

The bounded client-chain selection and encoding are original Clyth protocol integration. x509@0.4.1 supplies pre-existing issuer name, certificate constraints and leaf-signature checks. Their underlying arithmetic and parsing retain the recorded Apache-2.0 and permissive upstream attributions. The TLS Certificate message follows RFC 8446 section 4.4.2.

See [the license index](ExternalLicenses.md) for copyright holders, exact license texts and source references.
