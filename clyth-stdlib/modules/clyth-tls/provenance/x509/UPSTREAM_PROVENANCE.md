# Implementation provenance

x509@0.4.1.

The native TLS preview supplies the expanded validator, bounded path builder, policy, local direct-CRL handling and public-key operations. The Clyth-specific path representation and API remain independently maintained. PROFILE.md documents the limits.

## mbedtls-pkix-public-sha2-ec

Native port or adapted implementation.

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

Files include `path.clyth`, `ecdsa.clyth`, `wide_hash.clyth`.

[Upstream source](https://github.com/Mbed-TLS/mbedtls/tree/068ff080b369adfac81509f9b57b2afabaf82dc5)

## mbedtls-sha256

Source dependency via sha256@0.1.0.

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

Native port or adapted implementation.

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

Files include `certificate.clyth`, `rsa.clyth`.

[Upstream source](https://github.com/Mbed-TLS/mbedtls/tree/068ff080b369adfac81509f9b57b2afabaf82dc5)

## Dependencies

sha256@0.1.0

## Build and testing

The SDK supplies musl, mimalloc and the target runtime. Build and qualification tools are recorded separately from runtime inputs.

## Client credential changes

The client-role TLS 1.3 transcript, credential selection and Kubernetes integration are original Clyth adaptations and integration work. RSA arithmetic and certificate parsing retain their pinned Mbed TLS implementation provenance. RFC 8446 §§4.2.3–4.4.4 specifies the protocol.

See [the license index](ExternalLicenses.md) for copyright holders, exact license texts and source references.
