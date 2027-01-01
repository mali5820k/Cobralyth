# Implementation provenance

Original Clyth contributions are copyright (c) 2026 Muhammad H. Ali under MIT. Upstream terms remain in effect for the adapted portions.

## Dependencies and references

Independent Clyth implementation of [gRPC over HTTP/2](https://github.com/grpc/grpc/blob/master/doc/PROTOCOL-HTTP2.md). The HTTP/2, HPACK and H2O portions come from clyth-http via its existing public functions. Keep the HTTP and TLS dependency notices. Python grpcio 1.86.1 (Apache-2.0) is the test server only.
