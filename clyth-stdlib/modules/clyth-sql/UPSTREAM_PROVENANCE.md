# Implementation provenance

Copyright (c) 2026 Muhammad H. Ali. Original Clyth work is MIT licensed. Adapted files remain subject to their upstream terms.

## [pgx](https://github.com/jackc/pgx/tree/5e583fa7aabfa88b796292f849fc9d7d75ac159d)

Copyright (c) 2013-2021 Jack Christensen under [MIT](licenses/pgx/LICENSE). Revision `5e583fa7aabfa88b796292f849fc9d7d75ac159d`.

Clyth SQL adapts startup and extended query framing, parameter binding and result draining. Clyth TLS adapts the SCRAM client transcript, challenge parsing, proof and server verification. Clyth uses its own bounded cursors, socket deadlines, random bytes and secret buffers. No Go runtime or libpq is linked.

- [pgconn/auth_scram.go](https://github.com/jackc/pgx/blob/5e583fa7aabfa88b796292f849fc9d7d75ac159d/pgconn/auth_scram.go) · SHA-256 `19aabccfc446ebbf82d2258a97a03ce9acdb012d62a8a4a9c157349dd3bc36bd`
- [pgconn/pgconn.go](https://github.com/jackc/pgx/blob/5e583fa7aabfa88b796292f849fc9d7d75ac159d/pgconn/pgconn.go) · SHA-256 `08a383a3160fb1ba9c901b1aa0e6d0d53b435a3789c0481019b124a79cbe71e9`
- [pgproto3/startup_message.go](https://github.com/jackc/pgx/blob/5e583fa7aabfa88b796292f849fc9d7d75ac159d/pgproto3/startup_message.go) · SHA-256 `b857161e69ae3cad4f1d9f70c8b9a5c78b16fcda29704a2a1b9086d6e6196387`
- [pgproto3/bind.go](https://github.com/jackc/pgx/blob/5e583fa7aabfa88b796292f849fc9d7d75ac159d/pgproto3/bind.go) · SHA-256 `aefdff38eda3ebbd5a07aaffbd016c999a5c5000d54b185bd888ae17f3ac7445`
- [pgproto3/parse.go](https://github.com/jackc/pgx/blob/5e583fa7aabfa88b796292f849fc9d7d75ac159d/pgproto3/parse.go) · SHA-256 `68146b6b6b8b68885ed63c5d039be39a57ff612884918f4a44fa5db4be8f5f63`
- [pgproto3/execute.go](https://github.com/jackc/pgx/blob/5e583fa7aabfa88b796292f849fc9d7d75ac159d/pgproto3/execute.go) · SHA-256 `e82ab4be5c35f360f03eff8063eefa0cb7af0ac7061cba5a84a0d346dec74baf`
- [pgproto3/row_description.go](https://github.com/jackc/pgx/blob/5e583fa7aabfa88b796292f849fc9d7d75ac159d/pgproto3/row_description.go) · SHA-256 `91d6f3db66566f9881ace96c29a4becee309f374b37f3faef45f91f290fdd88d`
- [pgproto3/data_row.go](https://github.com/jackc/pgx/blob/5e583fa7aabfa88b796292f849fc9d7d75ac159d/pgproto3/data_row.go) · SHA-256 `bbf4ee642054ff2c6c60e0a48a4f2cddd9e461137468b410fa6e5dff262eb151`

## [sqlittle](https://github.com/alicebob/sqlittle/tree/4edd2560b8519f0afe0a702c690a5dc2452af2d5)

Copyright (c) 2018 Harmen under [MIT](licenses/sqlittle/LICENSE). Revision `4edd2560b8519f0afe0a702c690a5dc2452af2d5`.

The Clyth snapshot reader adapts varints, table page traversal, overflow payloads and record decoding. It uses an owned input image, bounded page traversal and typed accessors. It does not embed SQLite or a query engine.

- [db/bits.go](https://github.com/alicebob/sqlittle/blob/4edd2560b8519f0afe0a702c690a5dc2452af2d5/db/bits.go) · SHA-256 `3c8764a5d57f8e1e306cc7ebe7365984d1c8fc7c596b46b4de7b7edbac7d721e`
- [db/btree.go](https://github.com/alicebob/sqlittle/blob/4edd2560b8519f0afe0a702c690a5dc2452af2d5/db/btree.go) · SHA-256 `1e6eb166ee3a74ae4338ca115d8fdaa91457b3f998876824a839e27759afa8fd`
- [db/payload.go](https://github.com/alicebob/sqlittle/blob/4edd2560b8519f0afe0a702c690a5dc2452af2d5/db/payload.go) · SHA-256 `07c23622e34f929810a995972b44305d16cdf9af1228014a337c2a1c760da5c4`
- [db/record.go](https://github.com/alicebob/sqlittle/blob/4edd2560b8519f0afe0a702c690a5dc2452af2d5/db/record.go) · SHA-256 `08c2b9da4affdcec2ac0ef62127c6123e1e8e3b8d3ab987c805001ea2c809f6e`

PostgreSQL and Python sqlite3 generate integration fixtures only.
