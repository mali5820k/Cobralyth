# Implementation provenance

The SDK builds [OpenSSL 4.1.1](https://github.com/openssl/openssl/releases/tag/openssl-4.1.1) from the original release archive under Apache-2.0. The archive SHA-256 is `cb6a1080edd2f71fd0cf785d57df479fe67998aa166151f407cb50e50db8fc62`. Copyright and license terms of the OpenSSL Project authors and contributors remain in effect. See [license](licenses/openssl-LICENSE).

OpenSSL provides the handshake, X.509 path and identity checks, TLS record protection and EVP algorithms. Clyth supplies socket ownership, the trust configuration, API, error and timeout handling. The compiler's `compiler/development/architecture/openssl` directory contains the checked adapter, library build and source pin. Clyth's transport, DNS validation and examples adapt the Clyth project's own MIT-licensed code. No upstream endorsement or independent review of this adapter is implied.
