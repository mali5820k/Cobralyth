# clyth-parsers

Read TOML tables, arrays of tables, inline tables, strings, integers, booleans and arrays. Tested on Linux x86-64 with Clyth v1.1.0. Both assignment modes can import this package.

## Read configuration

Use `kind(path)` to distinguish an integer, string, boolean or array. `value(path)` returns the original integer spelling, decoded string, boolean text or array length as text. `integer(path)` and `boolean(path)` require the matching type. An indexed path such as `server.ports[1]` selects the second element. The [example](examples/toml-read.clyth) prints `api:8081`.

Supports bare and dotted keys, tables, single-line and multiline strings, including Unicode escapes and backslash continuations in double-quoted text, signed decimal and unsigned hexadecimal, binary or octal integers with separators, booleans, nested arrays and comments. No quoted keys, floats or dates. The input itself accepts UTF-8. Limit 1 MiB, 8,192 entries and 32 array levels. Invalid values raise TomlError. The comparison requires Python 3.11 or newer.

## Select a table by index

```toml
[[servers]]
endpoint = { host = "local", port = 0x1F90 }
[[servers]]
endpoint = { host = "spare", port = 8081 }
```

`settings.kind("servers")` gives `tables` and `settings.value("servers")` gives `"2"`. Use `settings.integer("servers[0].endpoint.port")` to get 8080. The second host is at `servers[1].endpoint.host`. Inline tables are complete when the closing brace is read.

## Build and test

Use the coordinated offline registry from the deliverables workspace, or replace its path with a registry containing the release. Run from this repository. The tests use local files or loopback sockets.

```sh
mkdir -p .build
store="$(cd ../qualification/offline-registry && pwd)"
clythp --registry "$store" lock clyth-parsers@0.1.0 -o clyth.lock
clythp --registry "$store" --offline sync clyth.lock
clythp --registry "$store" --offline verify clyth.lock
clythc build examples/toml-read.clyth -o .build/example
.build/example
clythc build tests/toml-probe.clyth -o .build/probe
python3 -B tests/toml-reference.py .build/probe
```

For a manual build without a package registry, compile the source directly. There are no other Clyth package dependencies.

```sh
mkdir -p .build
clythc build-module . --no-packages --name clyth-parsers -o .build/library.cmod
clythc build examples/toml-read.clyth --no-packages --module clyth-parsers=.build/library.cmod -o .build/example
```

## Rebuild the release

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
