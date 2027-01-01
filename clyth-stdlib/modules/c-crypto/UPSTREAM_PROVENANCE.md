# Implementation provenance

The SDK uses the original C files from [Mbed TLS 3.6.7](https://github.com/Mbed-TLS/mbedtls/tree/068ff080b369adfac81509f9b57b2afabaf82dc5) for SHA-256 under Apache-2.0 and [Monocypher 4.0.2](https://github.com/LoupVaillant/Monocypher/tree/0d85f98c9d9b0227e42cf795cb527dff372b40a4) for BLAKE2b, X25519 and IETF ChaCha20-Poly1305 under BSD-2-Clause. See [license records](ExternalLicenses.md) for the upstream authors, copyrights and terms.

These are the reference files used during the native Clyth adaptation. The SDK builds them without translating their implementation. The compiler source includes `compiler/development/architecture/openssl/primitive-sources.tar.gz` and checks its digest before extraction. Clyth supplies typed one-shot operations, buffer lifetimes, length checks and error handling. Underlying license record IDs retain their historical Clyth names for notice deduplication.
