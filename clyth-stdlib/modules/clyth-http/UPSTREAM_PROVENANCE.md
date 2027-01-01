# Implementation provenance

Original Clyth integration is MIT licensed. Each component below retains its original source headers and license records. Internal imports were combined into a single module. BLAKE2b-256 identifies each input archive.

- [h2wire@0.1.0](provenance/h2wire/UPSTREAM_PROVENANCE.md) · [h2wire notices](provenance/h2wire/ExternalLicenses.json) · `3616eb5caeacebf5290d68bf42ae0a8bc6219c80b387c8cb9cb147b96d853cb0`
- [web@0.1.2](provenance/web/UPSTREAM_PROVENANCE.md) · [web notices](provenance/web/ExternalLicenses.json) · `bc9b3cebdf420f8048cf9dcb1f21a238cd2040394d462c75530e15e0a4666bb9`
- [httpsread@0.2.1](provenance/httpsread/UPSTREAM_PROVENANCE.md) · [httpsread notices](provenance/httpsread/ExternalLicenses.json) · `32619507041acb112d4b5e79409dbf131137375546aa05fdd45af99da213ea02`

## Application adapters and WebSockets

Original Clyth routing adapters, examples and limited HTTP/1.1 WebSocket implementation by Muhammad H. Ali (2026, MIT). The handshake, framing and text checks follow RFC 6455, sections 4, 5, 7 and 8. The fixed-size handshake digest follows the SHA-1 specification in RFC 3174 and uses the existing Base64 encoder. Caddy is an optional external TLS endpoint. Its source and binary are not distributed here.
