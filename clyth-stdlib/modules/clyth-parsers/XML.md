# clyth-parsers

Read XML events with optional namespace resolution, attributes, CDATA and character references. Tested on Linux x86-64 with Clyth v1.1.0. Both assignment modes can import this package.

## Read events

Call `next()` until it returns false to validate the complete document. `kind()` returns start, text or end. `value()` holds the name or decoded text. Inspect `attributes()`, `attributeName(i)` and `attribute(name)` on start events. An empty element reports both start and end. The [example](examples/xml-read.clyth) prints `42 Tea & coffee`.

The reader holds the whole UTF-8 document. It accepts ASCII element and attribute names, quoted attributes, numeric references, the five predefined entities, comments, processing instructions and CDATA. Names retain literal prefixes by default. No DTD, external entities, schema validation or encoding conversion. Declarations are skipped, not used to determine encoding. Limit 16 MiB, 256 nested elements and 256 attributes per element. Discard the reader after XmlError.

## Resolve names by URI

Call `doc.enableNamespaces()` before the first `next()`. With `<p:order xmlns:p="urn:shop" id="42"/>`, `expandedName()` returns `{urn:shop}order` for both start and end. On the start event `expandedAttributeName(1)` returns `id`. The declaration occupies index zero and has an empty expanded name. A default namespace applies only to elements. Local declarations shadow outer ones until their element ends. The reader rejects undeclared prefixes and duplicate expanded attributes. It allows 1,024 active declarations and URI strings of up to 4,096 bytes without a closing brace.

## Build and test

Use the coordinated offline registry from the deliverables workspace, or replace its path with a registry containing the release. Run from this repository. The tests use local files or loopback sockets.

```sh
mkdir -p .build
store="$(cd ../qualification/offline-registry && pwd)"
clythp --registry "$store" lock clyth-parsers@0.1.0 -o clyth.lock
clythp --registry "$store" --offline sync clyth.lock
clythp --registry "$store" --offline verify clyth.lock
clythc build examples/xml-read.clyth -o .build/example
.build/example
clythc build tests/xml-probe.clyth -o .build/probe
python3 -B tests/xml-reference.py .build/probe
```

For a manual build without a package registry, compile the source directly. There are no other Clyth package dependencies.

```sh
mkdir -p .build
clythc build-module . --no-packages --name clyth-parsers -o .build/library.cmod
clythc build examples/xml-read.clyth --no-packages --module clyth-parsers=.build/library.cmod -o .build/example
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
