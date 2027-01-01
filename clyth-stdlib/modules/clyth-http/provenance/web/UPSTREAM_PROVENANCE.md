# Implementation provenance

clyth-http 0.1.2.

Original Clyth integration, public interfaces, HTTP/1.1 connection reuse and ordered request buffering, state transitions and error handling. The component entries distinguish imported packages and native helper code.

## h2o

Dependency via h2wire@0.1.0.

License `MIT`. DeNA Co., Ltd.; Kazuho Oku; Fastly, Inc.; Tatsuhiro Tsujikawa and nghttp2 contributors; individual holders and years in the component notices.

Upstream revision: `8c95f0682c3ff573c8ab6451ed3587b82eb15a4d`.

Git commit `8c95f0682c3ff573c8ab6451ed3587b82eb15a4d`.

Pinned upstream source revision from the qualified component registry.

- `third-party/h2o-bench/h2o-8c95f0682c3ff573c8ab6451ed3587b82eb15a4d.tar.gz` — SHA-256 `2a30ed60b7d1a32572da188eef11570c7e402383ae2969fd9bec5ccb5aee4c4c`.

[Revision or distribution evidence](https://github.com/h2o/h2o/tree/8c95f0682c3ff573c8ab6451ed3587b82eb15a4d)

- This implementation is supplied by the declared dependency tree. Building a consuming module or executable propagates its notices.

[Upstream source](https://github.com/h2o/h2o/tree/8c95f0682c3ff573c8ab6451ed3587b82eb15a4d)

## Package dependencies

h2wire@0.1.0

## Compiler and runtime

The compiler adds its own linked standard-library and runtime notices to compiled outputs. A source package imports these separately from the SDK.

## Worker supervisor

Original Clyth implementation of multi-process worker startup, stop propagation, timeout escalation, and deterministic cleanup. The rev2 SDK supplies Linux process creation, pidfd signalling, waiting and close operations through its musl-backed platform ABI. No C source or external worker library is built by this package.

See [the license index](ExternalLicenses.md) for copyright holders, exact license texts and source references.
