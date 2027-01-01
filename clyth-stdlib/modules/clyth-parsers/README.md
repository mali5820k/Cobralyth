# clyth-parsers

Import `clyth-parsers` once. Use [YamlDocument](YAML.md) for nested mappings, [TomlDocument](TOML.md) for typed settings and [XmlReader](XML.md) for events. JSON remains in the standard prelude.

```clyth
import clyth-parsers
int32 main() {
    YamlDocument doc=new YamlDocument("name: demo\n");
    emitText(doc.scalar(doc.child(0,"name"))+"\n");
    return 0;
}
```

This prints `demo`. Change a previous import of clyth-yaml, clyth-toml or clyth-xml to clyth-parsers. The reader APIs are unchanged. The guides link to complete examples, format limits and reference comparisons for each supported subset. The tests use Python 3.11 or newer and PyYAML.

## Build and test

Run these commands from this module directory with the complete v1.1.0 SDK on your PATH. All module imports resolve offline. The tests use local files or loopback sockets.

```sh
mkdir -p .build
for format in yaml toml xml; do
    clythc build examples/$format-read.clyth -o .build/example
    .build/example
    clythc build tests/$format-probe.clyth -o .build/probe
    python3 -B tests/$format-reference.py .build/probe
done
```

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
