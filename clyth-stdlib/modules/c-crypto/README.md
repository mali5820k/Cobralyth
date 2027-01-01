# c-crypto

Direct Mbed TLS SHA-256 and Monocypher BLAKE2b-256, X25519 and IETF ChaCha20-Poly1305 bindings. The Linux v1.1.0 SDK includes this module and its static libraries. Add `import c-crypto` to the source that uses it. You can work offline.

## Hash three bytes

```clyth
import c-crypto

int32 main() {
    SecretBytes message=new SecretBytes(3);
    message.set(0,97);
    message.set(1,98);
    message.set(2,99);
    SecretBytes hash=mbedTlsSha256(message);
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

## Available operations

`mbedTlsSha256` and `monocypherBlake2b256` return 32-byte digests. `monocypherX25519` accepts 32-byte private and peer keys and rejects an all-zero result. Feed the result into a protocol-specific key derivation function. `monocypherChaCha20Poly1305Seal` and `monocypherChaCha20Poly1305Open` take a 32-byte key, nonce, associated data and message. They use the IETF nonce layout and one record per call.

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
