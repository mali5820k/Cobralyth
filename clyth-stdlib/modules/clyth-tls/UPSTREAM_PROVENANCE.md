# Implementation provenance

Original Clyth integration is MIT licensed. Each component below retains its original source headers and license records. Internal imports were combined into a single module. BLAKE2b-256 identifies each input archive.

- [sha256@0.1.0](provenance/sha256/UPSTREAM_PROVENANCE.md) · [sha256 notices](provenance/sha256/ExternalLicenses.json) · `4be1c40f0adc1a1e26482e2a0db863e7b4a9b98541e532ae2295a637b72ad89c`
- [aesgcm@0.1.0](provenance/aesgcm/UPSTREAM_PROVENANCE.md) · [aesgcm notices](provenance/aesgcm/ExternalLicenses.json) · `2a8fc93d04a488dc28547e953abd80eaa1065fb3db7c47a360b8831807dca029`
- [tlskeys@0.1.0](provenance/tlskeys/UPSTREAM_PROVENANCE.md) · [tlskeys notices](provenance/tlskeys/ExternalLicenses.json) · `1e1819cca7e8a8f87c6223937d6d73e50d1d6c03bd244b6024b5549165b21122`
- [x25519@0.1.0](provenance/x25519/UPSTREAM_PROVENANCE.md) · [x25519 notices](provenance/x25519/ExternalLicenses.json) · `be163af5889f93df09392857bca7482d5af3d31b3409bd57409e1baea203f5f8`
- [x509@0.4.1](provenance/x509/UPSTREAM_PROVENANCE.md) · [x509 notices](provenance/x509/ExternalLicenses.json) · `3aff2cfaa123f086fa992c32735fc234317a7b9bf2a35da462455babd6e0f70b`
- [p256@0.1.0](provenance/p256/UPSTREAM_PROVENANCE.md) · [p256 notices](provenance/p256/ExternalLicenses.json) · `3fee8f93cd034571d61831115fa3f0eaa6f2c467d3e5ab7db79dead1eaf6bfd5`
- [tlsrecords@0.3.0](provenance/tlsrecords/UPSTREAM_PROVENANCE.md) · [tlsrecords notices](provenance/tlsrecords/ExternalLicenses.json) · `7533499b0886255407746c53de2f0f26a80d7a6d4cfffbd33ede5d59dcee860c`
- [rsasecret@0.1.1](provenance/rsasecret/UPSTREAM_PROVENANCE.md) · [rsasecret notices](provenance/rsasecret/ExternalLicenses.json) · `b4306f0ffe6046db0ff6c17a7772fce57f18dc8f75d02f8ad0cdf7f3491183c5`
- [tlsclient@0.5.1](provenance/tlsclient/UPSTREAM_PROVENANCE.md) · [tlsclient notices](provenance/tlsclient/ExternalLicenses.json) · `f2f3496c69d6161c909e6f38ef257f7456f5afbcdecb7c0a42650c193f18a8fb`
- [tlsserver@0.2.1](provenance/tlsserver/UPSTREAM_PROVENANCE.md) · [tlsserver notices](provenance/tlsserver/ExternalLicenses.json) · `352a3eba05d8092514bf27470f61bc7344322056204f4d67a55bb0dd840377ef`
- [tlsio@0.3.1](provenance/tlsio/UPSTREAM_PROVENANCE.md) · [tlsio notices](provenance/tlsio/ExternalLicenses.json) · `7ee92cd029b6a170678081aa169959ccf130131913cd708ca1618bea3b4d66cb`
- [digest@0.1.0](provenance/digest/UPSTREAM_PROVENANCE.md) · [digest notices](provenance/digest/ExternalLicenses.json) · `5a91524c4da0c60d4d4d0253ab59c9d86e4a0f263352591625fe34886b4ddea0`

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
