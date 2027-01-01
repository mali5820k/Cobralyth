# clyth-http

HTTP/1.1, HTTP/2, routing, middleware, direct H2O APIs and an HTTPS client. JSON requests are limited to one 16 KiB TLS record including headers. Writes never follow redirects.

## Run the service

With the updated v1.1.0 SDK, imports resolve offline. Try [one route](examples/web/quickstart.clyth) or the [complete books API](examples/web/books.clyth). The last argument selects HTTP/1.1 or prior-knowledge HTTP/2. Each process owns an independent, in-memory store.

```sh
clyth build examples/web/books.clyth -o books
./books 8080 1
# In a second terminal
curl -i -H 'Content-Type: application/json' -d '{"title":"Dune"}' http://127.0.0.1:8080/books
curl http://127.0.0.1:8080/books/1
# Start a separate process for HTTP/2
./books 8081 2
# In another terminal
curl --http2-prior-knowledge http://127.0.0.1:8081/health
python3 -B tests/books.py ./books
```

Register named routes with `get`, `post`, `put`, `patch`, `delete` or `on(method, path, name)`. The first match wins. Use `serveHttp1<App>` or `serveHttp2<App>` with a string action handler. Add `WithMiddleware` to call `before` before resolution. Existing numeric `add` and `serveHttp` calls retain their original behavior.

The HTTP/1.1 echo endpoint accepts a WebSocket upgrade after checking the Origin. It handles one reply per text or binary message up to 65,535 bytes. Message callbacks receive the route, path and payload, without handshake headers. No extensions, server push API, subprotocol selection or WebSocket over HTTP/2. HTTPS and WSS use an external TLS terminator. With OpenSSL and an HTTP/2 build of curl installed, add `--caddy "$(command -v caddy)"` to the test command to exercise the [local TLS configuration](examples/web/Caddyfile). The example has no authentication or persistent data store. Keep it on loopback.

## Install and test

Run from this module directory with the Linux x86-64 v1.1.0 SDK on your PATH. The compiler resolves imports offline.

```sh
clythc build tests/check.clyth -o check
./check
```

Use `import clyth-http` in application source. Direct dependencies: c-openssl@1.1.0. The source archive is named `clyth-http.tar.gz`. For manual builds use the same module names with `build-module --name` and `--module`. The standard library is a compiler target.

## HTTP/2 from a Clythroutine

Give each routine its own socket, poller, buffers and HPACK state. Only the fixed lookup tables are shared. Kite checks those reads when building the module. Compile each dependency with the matching v1.1.0 SDK. A buffer capacity overflow raises H2BufferError.Capacity and an invalid consume count raises H2BufferError.Range.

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

## Idle HTTP/2 connections

A session keeps a partially received frame and any unsent response bytes.
After the last stream closes, it releases the empty input and output buffers.
For a service that continuously reuses connections, set
`server.retainIdleBuffers = true;` on your `HttpServer` before accepting peers.
With the direct H2O API, set the same field on `H2Session`. This lets each
drained buffer retain up to 4 KiB until disconnect, reducing allocations at
the cost of idle capacity. This limit covers the two wire buffers only.
It does not include stream state, header tables or request bodies.
