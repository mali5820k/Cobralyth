# Optional ecosystem components

The full source registry identifies files, pinned revisions, original copyright holders and license texts. Installed module and executable companions identify the components accompanying each output. The core SDK carries its own registry. Source-only experimental packages can be used independently.

| Component | Implementation and distribution |
|---|---|
| SecretBytes | Original MIT Clyth storage contract and Kite lowering. Explicit erasure and destruction of this owner lower to a volatile LLVM memory operation. Linux entropy comes through musl. |
| cdb, gui | Original semantic recording, projections, trace exchange and GUI client. The separate graphical host uses raylib 5.5 and raygui 4.0 under zlib and their retained component notices. The optional native source debugger uses host LLVM tools, binutils and GDB. |
| clythp | Original Clyth registry-index and lock formats, multi-source resolution, offline installation and HTTP handling with a native musl system adapter. The binary distribution uses statically linked OpenSSL 3.5.9 for HTTPS registries. Its original source notices and license metadata ship with the executable. |
| http, h2wire | Original HTTP/1.1 framing, application and worker APIs. The HTTP/2 engine uses the existing native Clyth port of H2O. The H2O module companions carry upstream implementation notices through the application link. |
| serial | Original Clyth package and Linux tty adapter. |
| digest, x25519, tlsrecords | The Blake2b, X25519 and ChaCha20/Poly1305 implementation sections adapt Monocypher 4.0.2 under BSD-2-Clause. Clyth owns the byte storage, checked interfaces, TLS record sequencing and framing. |
| sha256, tlskeys, x509 | SHA-256 and HKDF implementation sections and the constrained DER/RSA certificate verifier adapt Mbed TLS 3.6.7 under Apache-2.0. Clyth provides the lifetime and error contracts. |
| tlsclient, tlsio | Original Clyth TLS 1.3 handshake, ALPN, fatal alerts and stream composition. The client verifies the peer using the native module chain above. OpenSSL is an independent client-module test peer. |
| tlsserver | Experimental native Clyth server handshake, transcript and application traffic keys. A separate musl process performs only private RSA-PSS signing with pinned OpenSSL 3.5.9 libcrypto. Its builder supplies the OpenSSL notice record and original notice archive. |

The optimizer-resistant wipe does not claim erasure of every machine register or compiler spill. The experimental TLS modules require distinct security qualification before deployment with adversarial peers. The package manager continues to use its separately qualified OpenSSL transport.
