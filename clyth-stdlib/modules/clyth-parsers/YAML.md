# clyth-parsers

Read block and single-line flow collections and scalar text from one YAML document. Tested on Linux x86-64 with Clyth v1.1.0. Both assignment modes can import this package.

## Walk a document

Node zero is the root. Use `child(id,key)` to select a mapping entry and `item(id,index)` for a sequence. `scalar(id)` returns text, so the value `8080` remains a string. Iterate from zero to `count()-1` and inspect `parent`, `key` and `kind` for a complete traversal. The [example](examples/yaml-read.clyth) prints `local:8080` from the first server in a nested list.

The root can be a scalar, mapping or sequence. Collections can use block indentation or single-line flow syntax such as `servers: [{host: local, ports: [80, 443]}]`. Put a space after each plain key’s colon. Use the same child and item methods with either layout. The reader accepts block collections, including sequences of mappings, simple ASCII keys, comments, single quotes and double-quoted escapes including hexadecimal and Unicode scalar values. Indent children with spaces. No empty mapping values, tags, anchors, aliases, directives, multiline flow collections, multiline scalars or automatic typing. Input limit 1 MiB, 8,192 nodes and 64 block levels. Malformed input in this profile raises YamlError. The comparison requires PyYAML.

## Build and test

Use the coordinated offline registry from the deliverables workspace, or replace its path with a registry containing the release. Run from this repository. The tests use local files or loopback sockets.

```sh
mkdir -p .build
store="$(cd ../qualification/offline-registry && pwd)"
clythp --registry "$store" lock clyth-parsers@0.1.0 -o clyth.lock
clythp --registry "$store" --offline sync clyth.lock
clythp --registry "$store" --offline verify clyth.lock
clythc build examples/yaml-read.clyth -o .build/example
.build/example
clythc build tests/yaml-probe.clyth -o .build/probe
python3 -B tests/yaml-reference.py .build/probe
```

For a manual build without a package registry, compile the source directly. There are no other Clyth package dependencies.

```sh
mkdir -p .build
clythc build-module . --no-packages --name clyth-parsers -o .build/library.cmod
clythc build examples/yaml-read.clyth --no-packages --module clyth-parsers=.build/library.cmod -o .build/example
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
