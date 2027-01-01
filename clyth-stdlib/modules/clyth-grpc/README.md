# clyth-grpc

Unary, batch and interactive bidirectional gRPC calls over plaintext HTTP/2. Tested on Linux x86-64 with Clyth v1.1.0. Both assignment modes can import this package.

## Call a method

Supply the IPv4 address in host order, TCP port, HTTP authority, full method path, serialized request and local timeout in milliseconds. The returned string contains the response bytes. For example, a Protobuf client can use the generated path and pass the result of `event.encode()` directly.

```clyth
string reply=grpcUnaryPlain(2130706433,50051,"localhost","/workshop.Events/Echo",event.encode(),3000);
PbEvent echoed=decodePbEvent(reply);
```

The channel owns the socket and poller and releases both on completion or unwind. `grpcFrame` and `grpcUnframe` also work separately. Nonzero status raises `GrpcError.Status`. Missing trailers and compressed messages fail the call. Unary calls require exactly one reply.

## Send a bounded stream

[The stream example](examples/stream.clyth) sends three messages, including an empty one. The server replies with those messages and a 120,000-byte payload. A second call tests an empty stream. Each item is one serialized message. The caller keeps the input vector and owns the returned vector.

```clyth
Vector<string> requests=new Vector<string>();
requests.push("first");
requests.push("second");
Vector<string> replies=grpcStreamPlain(2130706433,50051,"localhost","/workshop.Events/Batch",requests,3000);
```

## Exchange messages as they arrive

Use [GrpcStream](examples/duplex.clyth) when the next request depends on a reply. The batch helper above sends the whole batch first. Both APIs use the same frame reader and flow control.

```clyth
GrpcStream call=new GrpcStream(2130706433,50051,"localhost","/workshop.Events/Chat",8000);
call.send("ready");
if (!call.next() || call.message()!="go") { return 1; }
call.send("second");
call.finish();
while (call.next()) { emitText(call.message()); }
```

Choose a server that speaks this exchange. The complete test uses two Clythroutines that each open and own a separate connection. The server waits for both before responding. Each worker sends its own 220,000-byte binary message, checks the echo, sends an empty message and closes its send side. The example also checks a late error and cancellation.

- `send` writes one message, waiting for connection and stream credit as needed. It buffers incoming DATA while waiting.
- `finish` ends the request side. Keep calling `next` until it returns false to verify the final status. A partial reply can precede an error. Read the current message with `message()` after a true result.
- `cancel` closes this call’s connection. Operations are synchronous within one routine. Give each concurrent call its own stream and discard a stream after any failure.

The timeout covers connection and exchange. The limits are 4 MiB in each direction per call including envelopes, 16 KiB per DATA frame, 64 KiB per header block, 4,096 incoming frames and 4,096 response messages. Received bytes stay buffered for the call. The standalone single-frame grpcFrame helper retains its 16,379-byte payload limit.

Use a trusted local network. TLS, multiplexing multiple calls on a socket, compression, retries and custom metadata are outside this client’s scope.

The [echo client](examples/echo.clyth) takes a port and reads event.bin. This test starts a disposable loopback service, runs four calls and checks the response and status. It requires grpcio for Python.

## Build and test

Run these commands from this module directory with the complete v1.1.0 SDK on your PATH. All module imports resolve offline. The tests use local files or loopback sockets.

```sh
mkdir -p .build
clythc build examples/echo.clyth -o .build/example
python3 -B tests/interop.py .build/example
clythc build examples/stream.clyth -o .build/stream
python3 -B tests/stream.py .build/stream
clythc build examples/duplex.clyth -o .build/duplex
python3 -B tests/duplex.py .build/duplex
clyth-memcheck tests/check.clyth
```

The only direct dependency is clyth-http 1.1.0. Its HTTPS implementation depends on clyth-tls. This client accepts counted bytes and does not require a particular serializer.

## Check a local development archive

```sh
python3 -B build-release.py --cli "$(command -v clythp)" --out .build/release
(cd .build/release && sha256sum --strict -c SHA256SUMS)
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
