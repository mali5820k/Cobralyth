# Certificate verification in clyth-tls

The verifier authenticates a TLS server against explicit trust anchors and returns an independently owned public key.

## Interfaces

`x509AuthenticateServer(leafDER, intermediateDERs, anchorDERs, dnsName, utc)` accepts an ASCII DNS reference identity and a trusted UTC instant formatted as YYYYMMDDhhmmssZ. The last two certificate containers are concatenations of complete DER envelopes. Only the local anchor argument confers trust. `x509AuthenticateAddress` accepts a 4-byte IPv4 or 16-byte IPv6 reference address instead of a DNS string. It checks the binary iPAddress SAN. Both return X509ServerKey with an owning byte vector and a TLS signature scheme.

`x509VerifyServerProof(key, scheme, certificateVerifyInput, signature)` requires the supplied scheme to match the authenticated key. Pass the complete TLS 1.3 server CertificateVerify context and transcript-hash framing. The module hashes the framed input with the signature scheme's hash. rsa_pss_rsae_sha256, ecdsa_secp256r1_sha256 and ecdsa_secp384r1_sha384 are supported for TLS handshake signatures. The compatibility function x509VerifyServerPath returns only an RSA modulus and rejects an EC leaf through that interface.

## Path policy

A search can use any suitable configured CA, including a trusted non-self-signed intermediate. Peer-provided certificates never become anchors. Alternate issuers, cross-signing, peer order and superfluous intermediates are supported. Every selected link verifies the signature over the original TBSCertificate bytes. Issuer name and available key identifiers select candidates. The path enforces basic constraints, path length, key usage, server EKU, inclusive validity bounds and name restrictions. Local CA policy requires critical CA basicConstraints and keyCertSign. Trust anchor certificate validity and supported constraints apply. The anchor's self-signature does not establish trust.

Service identity uses subjectAltName. DNS comparison is ASCII case-insensitive. One full leftmost wildcard matches exactly one label. The candidate also requires a multi-label wildcard suffix. Every DNS and IP SAN on a subordinate certificate must satisfy each applicable CA's permitted and excluded subtrees, even if a different SAN matched the requested service. Wildcards intersecting an excluded DNS child are rejected. IP address masks are required to be contiguous. Optional EKU and keyUsage on an end entity restrict it whenever present. A subject with no attributes requires a critical SAN. Exact DER name equality and ASCII case/space normalization for supported X.520 attributes are implemented. Other supported UTF-8/IA5/Printable values compare by DER. Multi-valued RDNs check SET ordering.

RSA certificate signatures support PKCS#1 v1.5 and PSS with SHA-256/384/512. PSS requires the same MGF1 hash, its digest size in salt octets, and the default trailer. RSA public keys have exponent 65537 and 2048, 3072 or 4096 bits. ECDSA certificate signatures support SHA-256/384/512 with named P-256 or P-384 issuer keys. The verifier checks uncompressed SEC1 coordinates, curve membership, signature integer encoding and scalar ranges. It uses variable-time public arithmetic. All operations in the certificate verifier consume public material and are unsuitable for signing or private key agreement.

Limits are 65,536 bytes per certificate, up to 16 peer intermediates within 1 MiB, 512 configured roots within 8 MiB, eight path intermediates and 256 candidate signature verifications. Uninterpretable or expired CA candidates cannot establish a path. An invalid leaf, unknown critical extension, unsupported constraint form or exhausted search rejects authentication. A malformed enclosing certificate length rejects the supplied bundle.

Non-DNS/IP name constraints, full directory name normalization, CT, delegated or incremental revocation, online OCSP and CRL fetching, external distrust dates and issuer-specific trust purposes require separate support. The caller must preserve OS trust metadata when selecting anchors. Exporting every system certificate to a flat positive anchor set can discard restrictions. Unsupported critical extensions fail closed. The compatibility API continues to reject policy-restricted paths. No general Web PKI, confidential-arithmetic or independent security-audit claim is implied.

[Certificate profile and path validation](https://www.rfc-editor.org/rfc/rfc5280) · [Service identity](https://www.rfc-editor.org/rfc/rfc9525) · [RSA certificate algorithms](https://www.rfc-editor.org/rfc/rfc4055) · [ECDSA identifiers](https://www.rfc-editor.org/rfc/rfc5758) · [TLS authentication](https://www.rfc-editor.org/rfc/rfc8446#section-4.4)

## Local revocation and policy

Use `x509AuthenticateServerWithCrls(leaf, intermediates, anchors, host, utc, crls)` to require revocation evidence. The address variant accepts the packed IP reference in the same position. The final input is a locally provisioned concatenation of complete DER v2 CRLs. The verifier authenticates a direct issuer CRL for every selected non-anchor certificate, including intermediates. It checks issuer identity, AKI/SKI, cRLSign, signature and the signed half-open update interval. A listed serial, empty input, absent issuer list, competing lists for one issuer, unsupported scope, malformed entry or expired list fails closed. The profile limits one snapshot to 2 MiB, 32 CRLs and 16,384 entries per list. The operator supplies a current snapshot and trustworthy UTC. The process performs no network discovery or persistent CRL-number rollback checking.

Use `x509AuthenticateServerPolicy(leaf, intermediates, anchors, host, utc, crls, requiredPolicy)` (or `x509AuthenticateAddressPolicy`) for an explicit application policy. A nonempty CRL vector also enables revocation for that path. Callers requiring both must reject an empty or unreadable configured CRL file. The final string contains canonical lowercase hex DER OID contents, for example `2a0304` for policy 1.2.3.4. The verifier checks the caller-selected policy from the trust anchor through the chosen path, preserving mapped issuer/subject domains, one-to-many alternatives, anyPolicy permissions, skip counters and self-issued intermediate handling. It declines critical qualifiers. It does not return a general policy tree or an arbitrary set of user policies. Publication of a policy or a CRL by a peer does not confer trust.

[CRLs and certification path processing](https://www.rfc-editor.org/rfc/rfc5280) · [Updated policy validation](https://www.rfc-editor.org/rfc/rfc9618)

## Qualification

From the clyth-tls checkout, use the production self-hosted compiler, OpenSSL 3.5, GNU binutils and Python 3. The tests create ephemeral local key material and remove it on exit. The allocation harness observes the compiled clyth-tls module with the existing musl/mimalloc linker.

```sh
src=.
out=.build/x509-qualification
python3 -B "$src/tests/qualify.py" --compiler "$(command -v clythc)" --out "$out/path"
python3 -B "$src/tests/crls.py" --compiler "$(command -v clythc)" --out "$out/crls"
python3 -B "$src/tests/cleanup.py" --compiler "$(command -v clythc)" --out "$out/cleanup"
```

Seven pinned C2SP/Wycheproof files test the original DER-encoded ECDSA and RSA signature acceptance sets. The test verifies each input SHA-256 and classifies unsupported RSA exponents separately. The vector files are test inputs only.

```sh
mkdir -p "$out/vectors"
rev=c0cfeee0654850a5f407628a00381e6e685227cd
for file in ecdsa_secp256r1_sha256_test ecdsa_secp384r1_sha384_test \
    rsa_pss_2048_sha256_mgf1_32_test rsa_pss_2048_sha384_mgf1_48_test \
    rsa_signature_2048_sha256_test rsa_signature_2048_sha384_test rsa_signature_2048_sha512_test
do
    curl -fsSLo "$out/vectors/$file.json" "https://raw.githubusercontent.com/C2SP/wycheproof/$rev/testvectors_v1/$file.json"
done
python3 -B "$src/tests/wycheproof.py" --compiler "$(command -v clythc)" --vectors "$out/vectors" --out "$out/signatures"
```

See [implementation provenance](UPSTREAM_PROVENANCE.md) for the Mbed TLS revision and license. The path-search policy, IP/DNS handling, resource limits and qualification harnesses are Clyth work.
