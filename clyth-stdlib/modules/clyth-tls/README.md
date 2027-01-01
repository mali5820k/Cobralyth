# clyth-tls

Use `import clyth-tls` to select the Clyth implementation. For upstream OpenSSL use `import c-openssl`. The two APIs have distinct channel types and may coexist in one application. Neither falls back to the other.

TLS 1.3 client, server, stream, record layer, certificate profiles, RSA, SHA-2, BLAKE2b, P-256, X25519 and authenticated encryption. Certificate support is limited to the implemented profiles. Independent review remains outstanding.

RSA-PSS with SHA-256 signs TLS CertificateVerify transcripts for clients and servers. Supported moduli are 2048, 3072 and 4096 bits with public exponent 65537. The signature API does not encrypt messages. There is no RSA-OAEP or AES-256 API in this release. Symmetric record protection includes AES-128-GCM and ChaCha20-Poly1305.

For local verification, build `examples/rsasecret/sign.clyth` into `sign`, then run `python3 -B tests/verify-signatures.py --app ./sign --role server --out .build/server`. Use `sign-client.clyth` with `--role client` for the second role. OpenSSL is the independent test reference.

## Install and test

The v1.1.0 SDK resolves this module offline. From the package checkout run

```sh
clyth build tests/check.clyth -o check
./check
```

Use `import clyth-tls` in application source. Direct dependencies: none. The source archive is named `clyth-tls.tar.gz`. For manual builds use the same module names with `build-module --name` and `--module`. The standard library is a compiler target.

## Check a local development archive

```sh
python3 -B build-release.py --cli "$(command -v clythp)" --out .build/local
(cd .build/local && sha256sum --strict -c SHA256SUMS)
```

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

## SCRAM-SHA-256

The PostgreSQL and Kafka clients share a client-side SCRAM exchange in src/tlskeys/scram.clyth. It requires a random nonce, 4,096 to 65,536 iterations and a matching server verifier. Supply prepared password bytes. This profile omits SASLprep and channel binding. Authentication alone does not encrypt the transport. Independent review is outstanding.
