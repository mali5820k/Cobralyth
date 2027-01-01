# c-openssl

TLS 1.3 sessions, hashes, key derivation, authenticated encryption, key agreement and RSA-PSS using upstream OpenSSL 4.1.1. The Linux v1.1.0 SDK includes this module and its static libraries. Add `import c-openssl` to the source that uses it. You can work offline.

## Hash three bytes

```clyth
import c-openssl

int32 main() {
    SecretBytes message=new SecretBytes(3);
    message.set(0,97);
    message.set(1,98);
    message.set(2,99);
    SecretBytes hash=openSslSha256(message);
    emitNumber(hash.size());
    emitByte(10);
    return 0;
}
```

From this repository run the following commands. The example prints `32`, the digest length in bytes. The tests check the actual bytes and return zero on success.

```sh
mkdir -p .build
clyth build examples/hash.clyth -o .build/hash
.build/hash
clyth build tests/check.clyth -o .build/check
.build/check
```

Inputs are borrowed for the call. Keep private inputs in `SecretBytes`. Returned buffers are separate owners. Seal operations append a 16-byte authentication tag to the ciphertext. Supply a fresh unique 12-byte nonce for each message under a key. Pass the same associated data to open. Invalid inputs and authentication failures raise an exception. A failed open never returns plaintext.

## TLS client and server

Build the loopback client and the single-exchange HTTPS example. The test needs Python 3, curl with HTTP/2, and the OpenSSL command line to create disposable certificates.

```sh
clyth build examples/tlsclient/get.clyth -o .build/get
clyth build examples/tlsserver/native-https.clyth -o .build/service
python3 -B tests/native-service.py --server .build/service --out .build/results
```

Use `openSslConnectIPv4` with a numeric endpoint, a positive timeout in milliseconds, DER trust anchors and an independent expected identity. The channel owns its socket and releases it on scope exit. Use `closeWrite()` for orderly shutdown. A failed handshake always fails closed. The client checks a DNS or canonical IPv4 identity against the certificate SAN. The server uses `OpenSslContext` and `openSslAccept`. See the examples for ALPN and identity setup.

## Cryptography

`openSslSha256`, `openSslSha384`, `openSslSha512`, `openSslHmacSha256`, `openSslHkdfSha256` and `openSslPbkdf2Sha256` use libcrypto. PBKDF2 returns 32 bytes and requires a caller-selected positive iteration count. The AEAD pairs are `openSslAesGcmSeal/Open` for 16- or 32-byte keys and `openSslChaCha20Poly1305Seal/Open` for 32-byte keys.

`openSslX25519` takes two 32-byte inputs. `openSslP256` takes a DER private key and DER SubjectPublicKeyInfo. Treat the shared secret as key derivation input. `openSslRsaPssSign` takes a DER private key, message and key size (2048, 3072 or 4096). `openSslRsaPssVerify` takes DER SubjectPublicKeyInfo, message and signature. Both use SHA-256 with a digest-length salt.

## Choosing a provider

The native `clyth-tls` module remains available alongside the bindings. The project has no funding for a professional audit of its native implementations. The SDK uses upstream OpenSSL for HTTPS. Upstream reviews do not cover Clyth's integration. Report integration issues to this repository.

## Licensing & Implementation Provenance

| File | Description |
|---|---|
| [LICENSE](LICENSE) | MIT license covering original Clyth contributions, adaptations, and modifications. |
| [UPSTREAM_PROVENANCE.md](UPSTREAM_PROVENANCE.md) | Technical provenance, pinned upstream commits, original authors, applicable licenses, adapted components, and Clyth-specific modifications. |
| [ExternalLicenses.json](ExternalLicenses.json) | Canonical machine-readable external licensing records, including applicable license texts and copyright notices. |
| [ExternalLicenses.md](ExternalLicenses.md) | Generated human-readable representation of the external licensing records. |

Applicable upstream license terms and copyright notices remain in effect for their respective components. Retain original notices and the generated `.licenses.json` when redistributing compiled modules or applications. Run `python3 scripts/render-licenses.py --check` to verify the local inventory.


### Upstream Acknowledgment & Maintenance Responsibility

Clyth gratefully acknowledges the original developers, maintainers, and contributors whose open-source implementations have contributed to the development of its compiler, standard library, and package ecosystem.

Where an upstream implementation has been ported, translated, or adapted into Clyth, the resulting implementation is independently developed and maintained by the Clyth project. These adaptations are not official upstream releases and do not imply endorsement, affiliation, or maintenance responsibility on the part of the original developers.

Bug reports, feature requests, performance concerns, and support requests specific to Clyth implementations should be directed to the respective Clyth repository rather than to the original upstream maintainers.

All applicable upstream copyrights, licensing terms, and implementation provenance are preserved and acknowledged.
