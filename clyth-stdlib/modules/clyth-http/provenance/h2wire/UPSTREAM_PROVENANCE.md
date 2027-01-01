# Implementation provenance

clyth-h2o 0.1.0.

Native Clyth translations of selected H2O HTTP/2 wire, HPACK, priority, scheduler and buffer code. Per-file adjacent .license records preserve the contributors for each translation.

## h2o

Translated or adapted implementation.

License `MIT`. DeNA Co., Ltd.; Kazuho Oku; Fastly, Inc.; Tatsuhiro Tsujikawa and nghttp2 contributors; individual holders and years in the component notices.

Upstream revision: `8c95f0682c3ff573c8ab6451ed3587b82eb15a4d`.

Git commit `8c95f0682c3ff573c8ab6451ed3587b82eb15a4d`.

Pinned upstream source revision from the qualified component registry.

- `third-party/h2o-bench/h2o-8c95f0682c3ff573c8ab6451ed3587b82eb15a4d.tar.gz` — SHA-256 `2a30ed60b7d1a32572da188eef11570c7e402383ae2969fd9bec5ccb5aee4c4c`.

[Revision or distribution evidence](https://github.com/h2o/h2o/tree/8c95f0682c3ff573c8ab6451ed3587b82eb15a4d)

- buffer.clyth — lib/common/memory.c buffer reserve/consume.
- connection.clyth — lib/http2/connection.c preface, settings, ping, shutdown.
- dynamic.clyth — lib/http2/hpack.c dynamic header table and decoding.
- block.clyth — lib/http2/hpack.c request/response field validation.
- encode.clyth — lib/http2/hpack.c integer, literal and Huffman encoding.
- flatten.clyth — lib/http2/hpack.c output table and continuation frames.
- frame.clyth — lib/http2/frame.c frame envelope.
- hpack.clyth — lib/http2/hpack.c integer and Huffman decoder.
- priority.clyth — absolute-priority header parsing.
- scheduler.clyth — lib/http2/scheduler.c priority tree and queue.
- socket.clyth — lib/common/socket.c nonblocking read and write cursor.
- streams.clyth — lib/http2/connection.c and stream.c flow control and stream lifecycle.
- tables.clyth — HPACK static table, Huffman decode and bit-length tables (nghttp2/Fastly credit).
- timerwheel.clyth — lib/common/timerwheel.c intrusive timers.

Files include `block.clyth`, `buffer.clyth`, `connection.clyth`, `dynamic.clyth`, `encode.clyth`, `flatten.clyth`, `frame.clyth`, `hpack.clyth`, `priority.clyth`, `scheduler.clyth`, `socket.clyth`, `streams.clyth`, `tables.clyth`, `timerwheel.clyth`.

[Upstream source](https://github.com/h2o/h2o/tree/8c95f0682c3ff573c8ab6451ed3587b82eb15a4d)

## Package dependencies

This source package declares no Clyth package dependencies.

## Compiler and runtime

The compiler adds its own linked standard-library and runtime notices to compiled outputs. A source package imports these separately from the SDK.

See [the license index](ExternalLicenses.md) for copyright holders, exact license texts and source references.
