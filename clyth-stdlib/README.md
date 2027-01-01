# Clyth standard library

This directory in [Cobralyth](../README.md) contains the core library and all 17 modules shipped with Clyth 1.1.0. Run `./build.sh` from the repository root to build the compiler and library together.

## Use the SDK

Install the complete SDK for your CPU. You can also extract the portable archive and put its `bin` directory on your PATH. No package installation or registry is needed for standard modules. Save this as `main.clyth`.

```clyth
import clyth-parsers
import clyth-logging

int32 main() {
    TomlDocument app = new TomlDocument("name = 'Orbit'");
    stdout.println(app.value("name"));
    return 0;
}
```

```sh
clyth build main.clyth -o app
./app
```

Expected output is `Orbit`. Strings and the core collections are available immediately. Import each additional module that you call. A dependency of an imported module does not automatically expose its names.

## Find the implementation

The [core library](core/README.md) includes strings, arrays, Vector, List, Set, Map, sorting, JSON, file I/O, TCP and concurrency. Each link below opens the module's examples, API notes and limitations.

| Import | Purpose |
|---|---|
| [`c-crypto`](modules/c-crypto/README.md) | Mbed TLS and Monocypher primitives |
| [`c-openssl`](modules/c-openssl/README.md) | OpenSSL TLS sessions and EVP operations |
| [`clyth-cdb`](modules/clyth-cdb/README.md) | Debugger support and trace formats |
| [`clyth-cli`](modules/clyth-cli/README.md) | Command-line parsing and terminal controls |
| [`clyth-grpc`](modules/clyth-grpc/README.md) | gRPC messages and transport |
| [`clyth-gui`](modules/clyth-gui/README.md) | Windows, rendering and widgets |
| [`clyth-http`](modules/clyth-http/README.md) | HTTP/1.1, HTTP/2, HTTPS, WebSockets and H2O |
| [`clyth-kafka`](modules/clyth-kafka/README.md) | Kafka client |
| [`clyth-kubernetes`](modules/clyth-kubernetes/README.md) | Kubernetes API client |
| [`clyth-logging`](modules/clyth-logging/README.md) | Console streams and logging |
| [`clyth-math`](modules/clyth-math/README.md) | Numerical routines and calculus |
| [`clyth-parsers`](modules/clyth-parsers/README.md) | Structured data and configuration formats |
| [`clyth-plot`](modules/clyth-plot/README.md) | Function plots and data visualization |
| [`clyth-protobuf`](modules/clyth-protobuf/README.md) | Protocol Buffers wire encoding and schemas |
| [`clyth-serial`](modules/clyth-serial/README.md) | Serial communication on Linux |
| [`clyth-sql`](modules/clyth-sql/README.md) | PostgreSQL and SQLite interfaces |
| [`clyth-tls`](modules/clyth-tls/README.md) | Native TLS profile and Clyth primitives |

For sensitive applications prefer the upstream bindings. The native TLS implementation has no independent professional audit. Its certificate and signing requirements differ from OpenSSL.

## Maintain and release

Work directly in `core/` or `modules/<import>/`. Keep tests, examples, original notices and provenance beside the affected implementation. [Release instructions](RELEASING.md) cover the offline comparison with an installed SDK, the single source artifact and the publication checklist.

## Licensing & Implementation Provenance

Original contributions are covered by [LICENSE](LICENSE) and the individual licenses in each module. Original copyright notices and license terms remain in effect. See the [attribution index](UPSTREAM_PROVENANCE.md) for the source records, license texts and notices. Direct issues about Clyth implementations to this repository. The original projects do not maintain or endorse the Clyth adaptations.

The [notice index](ExternalLicenses.md) links each module to its license records. Its [JSON version](ExternalLicenses.json) includes the SHA-256 of each canonical record.

### Upstream Acknowledgment & Maintenance Responsibility

Clyth gratefully acknowledges the original developers, maintainers, and contributors whose open-source implementations have contributed to the development of its compiler, standard library, and package ecosystem.

Where an upstream implementation has been ported, translated, or adapted into Clyth, the resulting implementation is independently developed and maintained by the Clyth project. These adaptations are not official upstream releases and do not imply endorsement, affiliation, or maintenance responsibility on the part of the original developers.

Bug reports, feature requests, performance concerns, and support requests specific to Clyth implementations should be directed to the respective Clyth repository rather than to the original upstream maintainers.

All applicable upstream copyrights, licensing terms, and implementation provenance are preserved and acknowledged.
